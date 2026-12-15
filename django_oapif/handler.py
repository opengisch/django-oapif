import json
import re
from copy import copy
from datetime import date, datetime, time
from enum import StrEnum
from functools import cache, cached_property
from types import NoneType, UnionType, new_class
from typing import Annotated, Any, Literal, Union, cast, get_args, get_origin, overload
from uuid import UUID

from django.contrib.auth import get_permission_codename
from django.contrib.gis.db.models import Extent, GeometryField
from django.contrib.gis.db.models.functions import AsWKB, GeomOutputGeoFunc, IsEmpty, Transform
from django.contrib.gis.geos import GEOSGeometry, Polygon as GEOSPolygon
from django.core.exceptions import FieldDoesNotExist, FieldError, ImproperlyConfigured
from django.core.serializers.json import DjangoJSONEncoder
from django.core.validators import (
    BaseValidator,
    MaxLengthValidator,
    MaxValueValidator,
    MinLengthValidator,
    MinValueValidator,
    RegexValidator,
)
from django.db import NotSupportedError, connections, router, transaction
from django.db.models import (
    Case,
    CharField,
    DateTimeField,
    DurationField,
    EmailField,
    Field as ModelField,
    FileField,
    ForeignKey,
    Func,
    GeneratedField,
    GenericIPAddressField,
    IntegerField,
    ManyToManyRel,
    ManyToOneRel,
    Model,
    OuterRef,
    QuerySet,
    Subquery,
    TextField,
    TimeField,
    URLField,
    UUIDField,
    Value,
    When,
)
from django.http import HttpRequest
from django.utils.functional import lazystr
from ninja import Field, ModelSchema, Schema
from ninja.errors import HttpError, ValidationError
from ninja.orm.fields import TYPES, get_schema_field, title_if_lower
from ninja.schema import NinjaGenerateJsonSchema
from pydantic import (
    BeforeValidator,
    ConfigDict,
    PlainSerializer,
    SerializationInfo,
    TypeAdapter,
    ValidationError as PydanticValidationError,
    create_model,
    field_serializer,
)
from pydantic.config import ExtraValues

from django_oapif import jsonfg
from django_oapif.crs import CRS, CRS84, CRS84_SRID, BBox
from django_oapif.geojson import (
    CircularString,
    CircularStringParts,
    CompoundCurve,
    Coordinate2D,
    Coordinate3D,
    CurvePolygon,
    Feature,
    FeatureCollection,
    FeaturePatch,
    Geometry,
    GeometryCollection,
    JsonFgFeature,
    JsonFgFeatureCollection,
    JsonFgRootFeature,
    LineString,
    MultiCurve,
    MultiLineString,
    MultiPoint,
    MultiPolygon,
    MultiSurface,
    Point,
    Polygon,
)
from django_oapif.jsonfg import Profile
from django_oapif.schema import OAPIFLink
from django_oapif.utils import PatchSchema

try:
    import geoarrow.pyarrow as ga
    import pyarrow as pa

    ARROW_AVAILABLE = True

    # A page carries its own schema, so it has to be derived from the property types rather than
    # from the values: a column that happens to be all null on one page would otherwise come back
    # null-typed and no longer concatenate with the other pages.
    ARROW_TYPES = {
        bool: pa.bool_(),
        int: pa.int64(),
        float: pa.float64(),
        str: pa.string(),
        UUID: pa.string(),  # serialized with str() below
        date: pa.date32(),
        datetime: pa.timestamp("us", tz="UTC"),
        time: pa.time64("us"),
        bytes: pa.binary(),
    }
    # The other properties are written as in the JSON of the GeoJSON, to the type of their JSON schema:
    # decimals, durations and IP addresses as strings, for instance
    JSON_SCHEMA_ARROW_TYPES = {
        "boolean": pa.bool_(),
        "integer": pa.int64(),
        "number": pa.float64(),
        "string": pa.string(),
    }
    # Objects, arrays, and any value of no single JSON type, as JSON text: GDAL reads the canonical
    # JSON extension back as JSON, and QGIS as the same object or list fields as from GeoJSON
    JSON_TEXT_METADATA = {"ARROW:extension:name": "arrow.json"}
except ImportError:
    ARROW_AVAILABLE = False


# the GeoJSON schemas of the geometry formats, the curves having none but the generic one
GEOJSON_SCHEMAS = {
    "point": "Point",
    "multipoint": "MultiPoint",
    "linestring": "LineString",
    "multilinestring": "MultiLineString",
    "polygon": "Polygon",
    "multipolygon": "MultiPolygon",
    "geometrycollection": "GeometryCollection",
}

# the types of the columns that hold curves only, and the GeoJSON geometries PostGIS linearizes them to
LINEARIZED = {
    "CIRCULARSTRING": LineString,
    "COMPOUNDCURVE": LineString,
    "CURVEPOLYGON": Polygon,
    "MULTICURVE": MultiLineString,
    "MULTISURFACE": MultiPolygon,
}


def json_schema_type(annotation: Any) -> str | None:
    """The JSON type a property of this annotation is serialized to, if it has a single one."""
    try:
        return TypeAdapter(annotation).json_schema(mode="serialization").get("type")
    except Exception:  # noqa: BLE001
        return None


def limit_values(validators: list, kind: type[BaseValidator]) -> list[int | float]:
    """The numeric limits of the validators of a kind, leaving out those computed as they validate."""
    return [v.limit_value for v in validators if isinstance(v, kind) and isinstance(v.limit_value, int | float)]


def json_schema_pattern(pattern: str) -> str:
    """
    A Python regular expression anchored as JSON Schema's ECMA-262 ones are, with ^ and $: Django's end with \\Z,
    which ECMA-262 does not have. \\A and \\Z are anchors unless an odd number of backslashes precede them.
    """
    return re.sub(r"(?<!\\)((?:\\\\)*)\\([AZ])", lambda m: m[1] + ("^" if m[2] == "A" else "$"), pattern)


model_config = {
    "from_attributes": True,
    "validate_by_name": True,
    "serialize_by_alias": False,
    "loc_by_alias": False,
}


def parse_box2d(value: str) -> tuple[float, float, float, float]:
    """Read a PostGIS box, which comes as 'BOX(xmin ymin,xmax ymax)'."""
    xmin, ymin, xmax, ymax = map(float, value.removeprefix("BOX(").removesuffix(")").replace(",", " ").split())
    return xmin, ymin, xmax, ymax


class ReprojectedExtent(Func):
    """
    The extent of a geometry column in another CRS, as a PostGIS box. Reprojecting every geometry to get it
    would be slow, so the extent is computed where they are stored, and only its outline is reprojected:
    densified first, as the edges of a box curve once reprojected, and its corners alone would miss the
    bulge, over a kilometre across Switzerland.
    """

    output_field = TextField()

    def __init__(self, geometry, source_srid: int, target_srid: int):
        super().__init__(Extent(geometry))
        self.source_srid = int(source_srid)
        self.target_srid = int(target_srid)

    def as_sql(self, compiler, connection, **extra_context):
        extent, params = compiler.compile(self.source_expressions[0])
        box = f"ST_SetSRID({extent}::geometry, {self.source_srid})"
        # a box of no width, or no height, is cast to a line, which has a length but no perimeter
        step = f"GREATEST(ST_Perimeter({box}), ST_Length({box})) / 128"
        sql = f"Box2D(ST_Transform(ST_Segmentize({box}, {step}), {self.target_srid}))"
        return sql, (*params, *params, *params)


class CurveToLine(GeomOutputGeoFunc):
    """
    A geometry with its arcs linearized by PostGIS, into segments at most `tolerance` from them, or by default 32 a
    quarter of a circle. Symmetric, so that an arc two polygons share, like the boundary of two parcels, is made of
    the same points whichever way round each of them runs along it.
    """

    function = "ST_CurveToLine"

    def __init__(self, expression, tolerance: float | None = None, **extra):
        tolerance, tolerance_type = (32.0, 0) if tolerance is None else (float(tolerance), 1)
        symmetric = 1
        super().__init__(expression, Value(tolerance), Value(tolerance_type), Value(symmetric), **extra)


class Segmentize(GeomOutputGeoFunc):
    """A geometry with its segments split by PostGIS into ones no longer than `step`, in the unit of its CRS."""

    function = "ST_Segmentize"

    def __init__(self, expression, step: float, **extra):
        super().__init__(expression, Value(float(step)), **extra)


def reprojected(geometry: GEOSGeometry, srid: int) -> GEOSGeometry | Transform:
    """
    A geometry to compare with the ones stored in `srid`, reprojected by PostGIS when it is in another CRS: densified
    first, as its edges curve once reprojected, and its vertices alone would stray from them, by over 2 km for a box
    across Switzerland.
    """
    if geometry.srid == srid:
        return geometry
    # 64 segments an edge of a square, and at most 256 more points however many edges the geometry of a filter
    # has; a box of a single point gives a step of 0, which ST_Segmentize refuses
    step = geometry.length / 256
    return Transform(Segmentize(geometry, step) if step else geometry, srid)


def without(fields: tuple[str, ...], *excluded: tuple[str, ...]) -> tuple[str, ...]:
    """
    The fields minus the excluded ones, in their declared order. A set difference would do, but its
    order changes from one process to the next, and so would the columns of GeoArrow pages served by
    different workers, which then no longer concatenate.
    """
    removed = set().union(*excluded)
    return tuple(field for field in fields if field not in removed)


def reference_annotation(name: str) -> str:
    """
    The annotation of `query()` that a foreign key served as the `id_field` of the row it references is read from: of a
    prefix of its own, which no key, such as one named geometry, takes for that of the geometries.
    """
    return f"_oapif_ref_{name}"


class Representation(StrEnum):
    """
    The representations of a feature, whose bytes differ, and so must their strong entity tags (RFC 9110 8.8.3.3): the
    tag of a feature in each is the value of its `etag_field`, suffixed with the name of the representation, and with
    the CRS of its coordinates and the linearization of its curves, which change the bytes too.
    """

    GEOJSON = "geojson"
    JSONFG = "jsonfg"
    ARROW = "arrow"
    HTML = "html"


# the suffix of an entity tag, as etag_suffix() writes it, CRS.token() naming the CRS
ETAG_SUFFIX = re.compile(rf"\.(?:{'|'.join(Representation)})\.(?:crs84|\d+)(?:\.linear)?$")


def etag_suffix(representation: Representation, crs: CRS, linear: bool = False) -> str:
    """
    The suffix of the entity tags of the features of a response: its representation, the CRS of its coordinates, and
    `linear` when it linearizes the curves, as in `geojson.2056.linear`.
    """
    return f"{representation}.{crs.token()}" + (".linear" if linear else "")


def entity_tag(value: Any, suffix: str | None) -> str:
    """The entity tag, unquoted, of a feature whose `etag_field` has `value`, with the suffix of a response."""
    return f"{value}.{suffix}" if suffix else str(value)


def etag_field_value(tag: str) -> str:
    """The value of `etag_field` an unquoted entity tag of any response is made of: a tag without a suffix is it."""
    return ETAG_SUFFIX.sub("", tag)


def serialize_etag(value: str, info: SerializationInfo) -> str:
    """The tag property with the suffix its context gives: a feature serialized without one serves the value."""
    return entity_tag(value, (info.context or {}).get("etag_suffix"))


# the tag property: the value of etag_field, of any type, served as a string with the suffix of the response
EtagProperty = Annotated[str, BeforeValidator(str), PlainSerializer(serialize_etag, return_type=str)]


class OapifCollection[M: Model]:
    """
    Base class used to customize authorization and model operations.

    Attributes:
        id:
            The collection identifier when calling the API, eg: `https://example.com/oapif/collections/<id>/items`.
            If not defined, will be set to `model_class._meta.label_lower`.
        title:
            The collection title. If not defined, will be set to `model_class._meta.label`.
        description:
            The collection description.
        geometry_field:
            The collection geometry field. If not defined, the geometry field will be inferred from the model.
        fields:
            The list of fields that will be exposed as feature properties. If not defined, all fields will be used.
        readonly_fields:
            The list of fields that will be included in the feature properties, but won't be accepted in Create/Update operations.
        exclude:
            The list of fields to be excluded from the feature properties.
        ordering:
            The fields used to sort the queryset. Defaults to the model ordering, completed by the
            primary key so that pagination is stable.
        linearization_tolerance:
            The largest distance, in the unit of the storage CRS, between an arc and the segments that stand for it
            when a client asks for the curves linearized. Defaults to None, which draws a quarter of a circle with 32
            segments, as PostGIS does.
        id_field:
            A model field served as the feature id instead of the primary key, such as an id that the versions of a
            feature share, read-only: not a relation, and not null. The collection must keep its values unique among
            the rows of `get_queryset(request)`: they are not checked, and a duplicate makes `/items/{id}` fail. A
            foreign key to its model is served as that field of the row it references.
        etag_field:
            A char, text, UUID or integer field of the model whose value makes the entity tags of a feature, such as the
            id of its version: one for each representation, sent in the `ETag` header and served in `etag_property`,
            and evaluated against the `If-Match` header of a `PUT`, `PATCH` or `DELETE` by `check_if_match()`. The
            field itself is served read-only among the properties.
        etag_property:
            With `etag_field`, the property that serves the entity tag of a feature, read-only, refused in writes:
            the value of `etag_field`, suffixed as in the `ETag` header of the response, with its representation, its
            CRS and the linearization of its curves, as in `"<value>.geojson.crs84"`. By default `etag`, which no other
            field of the model may be named. Named as `etag_field`, it is served instead of that field.
        if_match_required:
            With `etag_field`, refuse a `PUT`, `PATCH` or `DELETE` without `If-Match` with a 428 Precondition Required.
    """

    id: str
    title: str
    description: str | None = None

    geometry_field: str | None
    fields: tuple[str, ...]
    readonly_fields: tuple[str, ...] = ()
    exclude: tuple[str, ...] = ()
    ordering: tuple = ()
    linearization_tolerance: float | None = None
    id_field: str | None = None
    etag_field: str | None = None
    etag_property: str = "etag"
    if_match_required: bool = False

    def __init__(self, model: type[M]) -> None:
        cls = type(self)
        self.model = model
        self.opts = model._meta
        self.id = getattr(cls, "id", model._meta.label_lower)
        self.title = getattr(cls, "title", model._meta.label)
        # the collections registered with this one, which OAPIF sets: those of the models its foreign keys reference
        # tell which keys are served as an id_field
        self.collections: dict[str, OapifCollection] = {}
        self._properties_schemas: dict[tuple, type[Schema]] = {}

        model_fields = model._meta.get_fields()

        self.srid = None
        self.geometry_field = None
        if not hasattr(cls, "geometry_field"):
            geometry_fields = [field for field in model_fields if isinstance(field, GeometryField)]
            if len(geometry_fields) == 1:
                self.srid = geometry_fields[0].srid  # type: ignore
                self.geometry_field = geometry_fields[0].name
            elif len(geometry_fields) > 1:
                raise ImproperlyConfigured(
                    f"Model {model} has more than one geometry field. Please use the `geometry_field` parameter to configure one."
                )
        elif geometry_field := getattr(cls, "geometry_field", None):
            field = self.model._meta.get_field(geometry_field)
            if isinstance(field, GeometryField):
                self.srid = field.srid
                self.geometry_field = field.name
            else:
                raise ImproperlyConfigured(f"Field {field} of model {model} is not a GeometryField.")

        self.fields = getattr(
            cls,
            "fields",
            tuple(
                field.name
                for field in model_fields
                if not isinstance(field, (ManyToOneRel, ManyToManyRel)) and field.name != self.geometry_field
            ),
        )

        self.foreign_key_fields = {
            field.name: field.remote_field.model for field in model_fields if isinstance(field, ForeignKey)
        }

        # refused as the collection is registered rather than at its first request: a key would be served as its row,
        # and a null as "None", which no item URL looks up
        if self.id_field and (
            not (id_field := model._meta.get_field(self.id_field)).concrete or id_field.is_relation or id_field.null
        ):
            raise ImproperlyConfigured(
                f"The id_field '{self.id_field}' of {model} is not a field of its own, neither a relation nor one that "
                "can be null."
            )
        # the types whose value the ETag header, which takes it as a string, and the property write alike, and never
        # null, which would be served as "None", which no If-Match could match
        tag_types = (CharField, TextField, UUIDField, IntegerField)
        if self.etag_field and (
            not isinstance(tag_field := model._meta.get_field(self.etag_field), tag_types) or tag_field.null
        ):
            raise ImproperlyConfigured(
                f"The etag_field '{self.etag_field}' of {model} is not a char, text, UUID or integer field that cannot "
                "be null."
            )
        # a property of that name would be served twice, the field and the tag
        if self.etag_field and self.etag_property != self.etag_field:
            names = {field.name for field in model_fields if not isinstance(field, (ManyToOneRel, ManyToManyRel))}
            if self.etag_property in names:
                raise ImproperlyConfigured(
                    f"The etag_property '{self.etag_property}' of {model} is a field other than its etag_field."
                )
        if self.if_match_required and not self.etag_field:
            raise ImproperlyConfigured(f"The collection of {model} requires If-Match, but has no etag_field.")

    def storage_crs(self) -> CRS | None:
        """The CRS the geometries are stored in, or None for a collection without geometry."""
        if self.srid is None:
            return None
        return CRS("OGC", CRS84_SRID) if self.srid == CRS84_SRID else CRS("EPSG", self.srid)

    def supported_crs(self) -> tuple[CRS, ...]:
        """
        Hook for specifying which CRS the collection can be queried in.
        """
        storage_crs = self.storage_crs()
        if storage_crs is None:
            return ()
        if storage_crs.srid == CRS84_SRID:
            return (storage_crs,)
        return (CRS("OGC", CRS84_SRID), storage_crs)

    def _geometry_in(self, crs: CRS):
        """The geometry field, reprojected when the crs is not the storage one."""
        return self.geometry_field if crs.srid == self.srid else Transform(self.geometry_field, crs.srid)

    @overload
    def query(self, request: HttpRequest, crs: CRS): ...

    @overload
    def query(self, request: HttpRequest, crs: CRS, bbox: BBox | None, bbox_crs: CRS): ...

    def query(
        self, request: HttpRequest, crs: CRS, bbox: BBox | None = None, bbox_crs: CRS | None = None
    ) -> QuerySet[M]:
        qs = self.get_queryset(request)
        fields = self.get_fields(request)
        qs = qs.only("pk", *(name for name in (self.id_field, self.etag_field) if name), *fields)
        # the id_field of the rows the foreign keys reference, which they are served as: in the query, not row by row,
        # and in a subquery rather than a join, which would leave out a row whose key the database does not check, as
        # legacy schemas have, once the row it references is gone, rather than serve it null
        references = {
            reference_annotation(name): Subquery(
                self.opts.get_field(name).related_model._base_manager.filter(pk=OuterRef(name)).values(id_field.name)
            )
            for name, id_field in self.reference_id_fields().items()
            if name in fields
        }
        if references:
            qs = qs.annotate(**references)
        if geom_field := self.geometry_field:
            qs = qs.annotate(_oapif_geometry=AsWKB(self._geometry_in(crs)))
            if bbox is not None:
                assert bbox_crs is not None
                bbox_geom = GEOSPolygon.from_bbox((bbox.xmin, bbox.ymin, bbox.xmax, bbox.ymax))
                bbox_geom.srid = bbox_crs.srid
                qs = qs.filter(**{f"{geom_field}__intersects": reprojected(bbox_geom, self.srid)})
        return qs

    def linearize(self, qs: QuerySet[M], crs: CRS) -> QuerySet[M]:
        """
        Linearize the curves of a queryset (as produced by `query()`, in `crs`), for GeoJSON: in the storage CRS,
        where the arcs are drawn, and then reprojected. PostGIS fails on an empty CurvePolygon, which has none.
        """
        geom_field = self.geometry_field and cast("GeometryField", self.model._meta.get_field(self.geometry_field))
        # the other columns have no curves to linearize
        if not geom_field or not geom_field.geom_type.startswith((*LINEARIZED, "GEOMETRY")):
            return qs
        linearized = CurveToLine(self.geometry_field, self.linearization_tolerance)
        if crs.srid != self.srid:
            linearized = Transform(linearized, crs.srid)
        linearized = Case(When(IsEmpty(self.geometry_field), then=None), default=linearized)
        return qs.annotate(_oapif_geometry=AsWKB(linearized))

    def get_queryset(self, request: HttpRequest) -> QuerySet[M]:
        """Return the model queryset."""
        qs = self.model._default_manager.get_queryset()
        ordering = self.get_ordering(request)
        if ordering:
            qs = qs.order_by(*ordering)
        return qs

    def resolve_item_id(self, request: HttpRequest, item_id: str) -> str:
        """
        Hook for mapping an item id sent by a client to the value to match in `id_field`, or without one in the
        primary key, of the row it stands for.

        The id comes from an item URL (`/items/{itemId}`) or from a foreign key referencing this collection in a
        write. By default it is returned unchanged.

        A collection whose rows get replaced, such as versions, can return the key of the current row for the id
        of a replaced one: a client like QGIS keeps sending the id it read, even after a newer version replaced
        that row. An `id_field` that the versions share spares that.
        """
        return item_id

    def reference_id_fields(self) -> dict[str, ModelField]:
        """
        The foreign keys served as the `id_field` of the rows they reference, and those fields, by the name of the key:
        the keys to the primary key of a model whose collections serve their features by an `id_field`.
        """
        references = {}
        for field in self.opts.get_fields():
            if not isinstance(field, ForeignKey) or field.primary_key or not field.target_field.primary_key:
                continue
            model = field.related_model
            id_fields = {other.id_field for other in self.collections.values() if other.model is model}
            # a value would be the id of a feature in one collection and not in the other
            if len(id_fields) > 1:
                raise ImproperlyConfigured(
                    f"The foreign key {self.opts.label}.{field.name} references {model._meta.label}, whose collections "
                    "serve their features by different id_field values"
                )
            if id_fields and (id_field := id_fields.pop()):
                references[field.name] = model._meta.get_field(id_field)
        return references

    def get_related_queryset(self, request: HttpRequest, field: ForeignKey) -> QuerySet:
        """
        Hook for the rows a foreign key of a written feature may take when it references no collection the user may
        view, such as a key to a model without one. By default any row of its model.

        As the queryset of `formfield_for_foreignkey` in the Django admin, it can keep fewer, such as those of the
        user: another key is refused, as one to a row that does not exist. The `limit_choices_to` of the key applies on
        top, as it does in the admin.

        A key to a model whose collections have an `id_field` is looked up by it: the queryset must then keep a single
        row of each id, as `get_queryset()` must, such as the current versions, or the key takes any of them.
        """
        return field.related_model._default_manager.all()

    def get_ordering(self, request) -> tuple:
        """
        Hook for specifying field ordering.

        The model ordering is kept, with the primary key appended as a tie breaker: without one,
        rows that compare equal can move between pages and be returned twice or not at all.
        """
        return self.ordering or (*self.opts.ordering, "pk")

    def get_fields(self, request, obj=None) -> tuple[str, ...]:
        """
        Hook for specifying fields.
        """
        return self.fields

    def get_exclude(self, request, obj=None) -> tuple[str, ...]:
        """
        Hook for specifying fields.
        """
        return self.exclude

    def get_readonly_fields(self, request, obj=None) -> tuple[str, ...]:
        """
        Hook for specifying custom readonly fields.
        """
        readonly_types = (GeneratedField, FileField)
        readonly_fields = {f.name for f in self.model._meta.get_fields() if isinstance(f, readonly_types)}
        return tuple(set(self.readonly_fields) | readonly_fields)

    def _readonly_fields(self, request: HttpRequest) -> tuple[str, ...]:
        """
        The fields not accepted in writes: those of `get_readonly_fields()`, and the `id_field` and the `etag_field`,
        the server's to keep whatever an override returns, as one without super() would: an id_field left out of a PUT
        would take its default, a fresh id.
        """
        return (*self.get_readonly_fields(request), *(name for name in (self.id_field, self.etag_field) if name))

    def save_model(self, _request: HttpRequest, obj: M, _change: bool) -> None:
        """Given a model instance save it to the database."""
        obj.save()

    def delete_model(self, _request: HttpRequest, obj: M) -> tuple[int, dict[str, int]]:
        """Given a model instance delete it from the database."""
        return obj.delete()

    def has_view_permission(self, request: HttpRequest, _obj: M | None = None) -> bool:
        """Returns True if the given request has permission to view objects in the collection,
        or a given object if defined.
        """
        codename_view = get_permission_codename("view", self.opts)
        codename_change = get_permission_codename("change", self.opts)
        can_view = request.user.has_perm(f"{self.opts.app_label}.{codename_view}")
        can_change = request.user.has_perm(f"{self.opts.app_label}.{codename_change}")
        return can_view or can_change

    def has_add_permission(self, request: HttpRequest, _obj: M | None = None) -> bool:
        """Returns True if the given request has permission to create objects in the collection,
        or a given object if defined.
        """
        codename = get_permission_codename("add", self.opts)
        return request.user.has_perm(f"{self.opts.app_label}.{codename}")

    def has_change_permission(self, request: HttpRequest, _obj: M | None = None) -> bool:
        """Returns True if the given request has permission to change objects in the collection,
        or a given object if defined.
        """
        codename = get_permission_codename("change", self.opts)
        return request.user.has_perm(f"{self.opts.app_label}.{codename}")

    def has_delete_permission(self, request: HttpRequest, _obj: M | None = None) -> bool:
        """Returns True if the given request has permission to delete objects in the collection,
        or a given object if defined.
        """
        codename = get_permission_codename("delete", self.opts)
        return request.user.has_perm(f"{self.opts.app_label}.{codename}")

    def check_if_match(self, request: HttpRequest, obj: M, etags: list[str]) -> None:
        """
        Hook evaluating the `If-Match` header before a `PUT`, `PATCH` or `DELETE` of `obj`, the row the item URL
        resolved to. Called only when the header is present and `etag_field` is set, in the transaction of the write,
        from the lookup of `obj` to its save or deletion.

        `etags` are the entity tags of the header, in order, unquoted, a weak one `W/"…"` as its strong one, and
        `["*"]` for `*`, the bare wildcard. Each is the value of `etag_field` it is made of: its suffix, such as
        `.geojson.crs84` or `.geojson.2056.linear`, is removed, the tag of any representation, CRS or linearization of
        the current version matching alike, and a tag without one is left as it is. A tag `"*"`, or one whose value is
        `*`, stays quoted, not to be taken for the wildcard. RFC 9110 13.1.1 compares strong tags only, but compression,
        as Django's GZipMiddleware or nginx apply it, weakens the tag of a response, which stays that of its
        representation, and the HTML page of a feature has a weak one.

        By default, it passes on `*` or on a tag equal to the value of `etag_field`, and raises a 412 Precondition
        Failed otherwise. It locks the row first, until the write commits: of two writes with the same tag, the second
        waits for the first, then finds the tag changed, or the row out of `get_queryset()`, as one that a new version
        replaced. A row of a view that PostgreSQL cannot lock, one that joins, groups or unites, takes a lock of the API
        instead, which only its writes wait for.

        An override may raise an exception of its own, and is responsible for the atomicity of its check and the
        write: it takes the locks it needs, the lookup of `obj` taking none, as a lock there would come before those
        of `save_model()`, and could deadlock with them.
        """
        if "*" in etags:
            return
        self._lock(obj)
        # the tag as the collection serves it, once the row is locked: none for a row it no longer serves
        tag = self.get_queryset(request).filter(pk=obj.pk).values_list(self.etag_field, flat=True).first()
        if tag is None or str(tag) not in etags:
            raise HttpError(412, "The feature has changed since it was read")

    def _lock(self, obj: M) -> None:
        """
        Lock the row of `obj` until the transaction commits, by its key alone, as the queryset of the collection may
        join or aggregate, which no lock can take. Nor can a view that joins, groups or unites, as the ones QGIS
        projects edit through with INSTEAD OF triggers: the row then takes an advisory lock of its table and key.
        """
        using = router.db_for_write(self.model)
        try:
            # in a savepoint, which the refusal rolls back to, rather than the transaction of the write
            with transaction.atomic(using=using):
                rows = self.model._base_manager.db_manager(using).select_for_update().filter(pk=obj.pk)
                rows.values_list("pk").first()
        except NotSupportedError:
            with connections[using].cursor() as cursor:
                cursor.execute(
                    "SELECT pg_advisory_xact_lock(hashtext(%s), hashtext(%s))", [self.opts.db_table, str(obj.pk)]
                )

    @cached_property
    def curved(self) -> bool:
        """Whether the geometry column holds curves only, like a CURVEPOLYGON one, rather than any geometry."""
        if self.geometry_field is None:
            return False
        geom_field = cast("GeometryField", self.model._meta.get_field(self.geometry_field))
        return geom_field.geom_type.startswith(tuple(LINEARIZED))

    @cache  # noqa: B019 the collections live as long as the app
    def get_geometry_schema(self, linearized: bool = False) -> type[Geometry] | None:
        """
        The schema of the geometries of the collection, or with `linearized` of the GeoJSON geometries that curves
        are linearized to.
        """
        if self.geometry_field is None:
            return None

        geom_field = cast("GeometryField", self.model._meta.get_field(self.geometry_field))
        # dim covers the usual GeometryField(dim=3); the suffix covers custom geom_type subclasses
        is_3d = geom_field.dim >= 3 or geom_field.geom_type.endswith(("Z", "ZM"))
        CoordType = Coordinate3D if is_3d else Coordinate2D

        curve_type = next((name for name in LINEARIZED if geom_field.geom_type.startswith(name)), None)
        if linearized and curve_type:
            GeometryType = LINEARIZED[curve_type][CoordType]
        elif geom_field.geom_type.startswith("POINT"):
            GeometryType = Point[CoordType]
        elif geom_field.geom_type.startswith("MULTIPOINT"):
            GeometryType = MultiPoint[CoordType]
        elif geom_field.geom_type.startswith("LINESTRING"):
            GeometryType = LineString[CoordType]
        elif geom_field.geom_type.startswith("MULTILINESTRING"):
            GeometryType = MultiLineString[CoordType]
        elif geom_field.geom_type.startswith("POLYGON"):
            GeometryType = Polygon[CoordType]
        elif geom_field.geom_type.startswith("MULTIPOLYGON"):
            GeometryType = MultiPolygon[CoordType]
        elif geom_field.geom_type.startswith("GEOMETRYCOLLECTION"):
            GeometryType = GeometryCollection[CoordType]
        elif geom_field.geom_type.startswith("CIRCULARSTRING"):
            # a CircularString longer than JSON-FG allows is served in parts, and comes back that way
            GeometryType = Annotated[
                CircularString[CoordType] | CircularStringParts[CoordType], Field(discriminator="type")
            ]
        elif geom_field.geom_type.startswith("COMPOUNDCURVE"):
            GeometryType = CompoundCurve[CoordType]
        elif geom_field.geom_type.startswith("CURVEPOLYGON"):
            GeometryType = CurvePolygon[CoordType]
        elif geom_field.geom_type.startswith("MULTICURVE"):
            GeometryType = MultiCurve[CoordType]
        elif geom_field.geom_type.startswith("MULTISURFACE"):
            GeometryType = MultiSurface[CoordType]
        else:
            GeometryType = Geometry[CoordType]

        if geom_field.null:
            return GeometryType | None
        else:
            return GeometryType

    def get_properties_schema(
        self,
        properties_fields: tuple[str, ...] | Literal["__all__"],
        optional_fields: tuple[str, ...] | Literal["__all__"] = (),
        *,
        extra: ExtraValues = "forbid",
    ) -> type[Schema]:
        # the foreign keys served as the id_field of the rows they reference
        id_fields = {
            field_name: id_field
            for field_name, id_field in self.reference_id_fields().items()
            if properties_fields == "__all__" or field_name in properties_fields
        }
        # built once for each of its arguments: ninja caches a model schema by its base class too, the new one each
        # build makes, and would keep one more with every request
        key = tuple(value if isinstance(value, str) else tuple(value) for value in (properties_fields, optional_fields))
        key += (extra, tuple(id_fields.items()))
        if (schema := self._properties_schemas.get(key)) is None:
            schema = self._properties_schemas[key] = self._build_properties_schema(
                properties_fields, optional_fields, extra, id_fields
            )
        return schema

    def _build_properties_schema(
        self,
        properties_fields: tuple[str, ...] | Literal["__all__"],
        optional_fields: tuple[str, ...] | Literal["__all__"],
        extra: ExtraValues,
        id_fields: dict[str, ModelField],
    ) -> type[Schema]:
        # ninja caches model schemas by model, name and fields, but not by config: were the name the
        # same for every extra behaviour, the output schema built by a GET would be handed to the next
        # POST, which would then silently drop unknown properties instead of rejecting them
        name = f"Properties{extra.capitalize()}"

        class Meta:
            model = self.model
            fields = properties_fields
            fields_optional = optional_fields

        # qualified as nested in the schema, so that pydantic does not take it for a field
        Meta.__qualname__ = f"{name}.Meta"
        body = {
            "__module__": __name__,
            "__qualname__": name,
            "model_config": ConfigDict(**model_config, extra=extra),
            "Meta": Meta,
        }
        # the JSON of pydantic writes times to the microsecond, and durations its own way: they are written
        # as Django does, whether ninja renders the features or the endpoints serialize them themselves. The
        # fields are not there to check yet: ninja adds them to a subclass of the one the body makes
        temporal = [
            field.name
            for field in self.model._meta.concrete_fields
            if isinstance(field, (DateTimeField, TimeField, DurationField))
            and (properties_fields == "__all__" or field.name in properties_fields)
        ]
        if temporal:
            serialize = field_serializer(*temporal, when_used="json-unless-none", check_fields=False)
            body["serialize_temporal"] = serialize(DjangoJSONEncoder().default)
        schema = new_class(name, (ModelSchema,), exec_body=lambda namespace: namespace.update(body))
        # the references, which query() annotates: declared again on a subclass, where they keep their position, as
        # ninja would warn of them declared along Meta.fields
        declared = {
            field_name: self._reference_property(field_name, id_field, optional_fields, extra)
            for field_name, id_field in id_fields.items()
        }
        # and the tag property of the features served, after the fields, or in the place of the etag_field named as it
        if self.etag_field and extra != "forbid":
            alias = None if self.etag_property == self.etag_field else self.etag_field
            declared[self.etag_property] = (EtagProperty, Field(validation_alias=alias))
        if declared:
            schema = create_model(name, __base__=schema, __module__=__name__, **declared)
        return schema

    def _reference_property(
        self,
        name: str,
        id_field: ModelField,
        optional_fields: tuple[str, ...] | Literal["__all__"],
        extra: ExtraValues,
    ) -> tuple:
        """The type and the field of the property of a foreign key served as the `id_field` of the row it references."""
        _, info = get_schema_field(
            self.opts.get_field(name), optional=optional_fields == "__all__" or name in optional_fields
        )
        python_type = TYPES.get(id_field.get_internal_type(), str)
        serving = extra != "forbid"
        # ninja makes a key that can be null, or is optional, default to None; any key is served null once the row it
        # references is gone, which a key the database does not check outlives
        if info.default is None or serving:
            python_type = python_type | None
        # read from the annotation of query() by the schemas that serve the features, those that ignore extra
        # properties, and by its name only in writes, which would take the annotation for the property otherwise
        alias = reference_annotation(name) if serving else None
        field = Field(info.default, title=info.title, description=info.description, validation_alias=alias)
        return python_type, field

    def get_feature_input_schema(self, request: HttpRequest) -> type[Feature]:
        fields = without(self.get_fields(request), self.get_exclude(request), self._readonly_fields(request))
        PropertiesSchema = self.get_properties_schema(fields)
        GeometrySchema = self.get_geometry_schema()
        return Feature[GeometrySchema, PropertiesSchema]

    def get_feature_patch_schema(self, request: HttpRequest) -> type[FeaturePatch]:
        fields = without(self.get_fields(request), self.get_exclude(request), self._readonly_fields(request))
        PropertiesSchema = self.get_properties_schema(fields)
        GeometrySchema = self.get_geometry_schema()
        return FeaturePatch[GeometrySchema, PatchSchema[PropertiesSchema]]

    def get_feature_properties_schema(self, request: HttpRequest) -> type[Schema]:
        fields = without(self.get_fields(request), self.get_exclude(request))
        # extra="ignore" is required for the serialization to go through ninja DjangoGetter
        return self.get_properties_schema(fields, extra="ignore")

    def get_feature_output_schema(self, request: HttpRequest) -> type[Feature]:
        PropertiesSchema = self.get_feature_properties_schema(request)
        # GeoJSON has no curves, but linearized, and no geometry for an empty curve
        GeometrySchema = self.get_geometry_schema(linearized=True) | None if self.geometry_field else None
        return Feature[GeometrySchema, PropertiesSchema]

    def get_jsonfg_feature_output_schema(self, request: HttpRequest, *, root: bool = False) -> type[JsonFgFeature]:
        """The schema of JSON-FG features, of the `root` of a document when served on their own."""
        PropertiesSchema = self.get_feature_properties_schema(request)
        FeatureSchema = JsonFgRootFeature if root else JsonFgFeature
        if not self.geometry_field:
            return FeatureSchema[None, None, PropertiesSchema]
        # a geometry is in the one or the other
        GeometrySchema = self.get_geometry_schema() | None
        return FeatureSchema[GeometrySchema, GeometrySchema, PropertiesSchema]

    def get_json_schema(self, request: HttpRequest) -> dict:
        properties_schema = self.get_properties_schema(without(self.get_fields(request), self.get_exclude(request)))
        schema = properties_schema.model_json_schema(
            by_alias=False,
            schema_generator=NinjaGenerateJsonSchema,
        )

        required_fields = set(schema.get("required", []))
        for field_name, field_props in schema["properties"].items():
            annotation = properties_schema.model_fields[field_name].annotation
            flatten_types(field_props, annotation, field_name in required_fields)
            describe_field(self.opts.get_field(field_name), field_props, annotation)

        # the field that identifies the features: id_field, or the primary key
        if (id_props := schema["properties"].get(self.id_field or self.opts.pk.name)) is not None:
            id_props["x-ogc-role"] = "id"
        # not a role of OGC API - Features Part 5, but a proposal: where a client finds the entity tag of each feature
        # it reads, to send in If-Match, rather than in the ETag of a GET of each. A string, whatever the type of the
        # etag_field, which it replaces when named as it
        if self.etag_field:
            schema["properties"][self.etag_property] = {
                "title": "Entity tag",
                "type": "string",
                "readOnly": True,
                "x-ogc-role": "etag",
            }

        # served but not written, which QGIS makes read-only fields of
        for field_name in self._readonly_fields(request):
            if field_name in schema["properties"]:
                schema["properties"][field_name]["readOnly"] = True

        if geom_field := self.geometry_field:
            geom_field = cast("GeometryField", self.model._meta.get_field(self.geometry_field))
            schema["properties"][geom_field.name] = {
                "title": "geometry",
                "x-ogc-role": "primary-geometry",
                "format": geometry_format(geom_field),
            }
        # QGIS orders the fields by their position, and alphabetically without one
        for position, field_props in enumerate(schema["properties"].values(), start=1):
            field_props["x-ogc-propertySeq"] = position
        schema["$schema"] = "https://json-schema.org/draft/2020-12/schema"
        schema["title"] = self.title
        return schema

    def get_queryables(self, request: HttpRequest) -> tuple[str, ...]:
        """
        Hook for specifying the properties the items can be filtered on, among the fields: the exposed ones and
        the geometry by default.
        """
        fields = without(self.get_fields(request), self.get_exclude(request))
        return (*fields, self.geometry_field) if self.geometry_field else fields

    def queryable_fields(self, request: HttpRequest, query: QuerySet) -> dict[str, ModelField]:
        """
        The field each queryable is typed and filtered by. A queryable is a field of the model, or a property that
        `query()` annotates on the queryset, typed by the field its annotation outputs. Any other name is an error
        of the collection.
        """
        fields: dict[str, ModelField] = {}
        for name in self.get_queryables(request):
            try:
                fields[name] = self.opts.get_field(name)
                continue
            except FieldDoesNotExist:
                pass
            try:
                fields[name] = query.query.annotations[name].output_field
            except KeyError as e:
                raise ImproperlyConfigured(
                    f"The queryable '{name}' of the collection {self.id} is neither a field of its model nor a "
                    "property its query() annotates"
                ) from e
            except FieldError as e:
                raise ImproperlyConfigured(
                    f"The queryable '{name}' of the collection {self.id} is annotated without an output_field: {e}"
                ) from e
        return fields

    def field_json_schema(self, name: str, field: ModelField) -> dict:
        """
        The schema of the property `name` served from `field`, optional, as the schema of the features describes
        one.
        """
        if field.verbose_name is None:
            # the field an expression outputs is bound to no model, which would have named it, and may be shared
            field = copy(field)
            field.verbose_name = name.replace("_", " ")
        if isinstance(field, GeometryField):
            return {"title": title_if_lower(field.verbose_name), "format": geometry_format(field)}
        if (id_field := self.reference_id_fields().get(name)) is not None:
            # a foreign key served as the id_field of the row it references, which filters compare it with
            python_type, info = self._reference_property(name, id_field, "__all__", "forbid")
        else:
            python_type, info = get_schema_field(field, optional=True)
        namespace = {"__module__": __name__, "__annotations__": {"value": python_type}, "value": info}
        schema = type("PropertySchema", (Schema,), namespace).model_json_schema(
            by_alias=False, schema_generator=NinjaGenerateJsonSchema
        )
        props = schema["properties"]["value"]
        flatten_types(props, python_type, required=False)
        describe_field(field, props, python_type)
        return props

    def get_queryables_schema(self, request: HttpRequest) -> dict:
        """
        The schema of the queryables, the one of the features restricted to them. A geometry also refers to its
        GeoJSON schema: QGIS only recognizes a geometry queryable by it, and would filter them itself otherwise.
        """
        queryables = self.get_queryables(request)
        schema = self.get_json_schema(request)
        # but the tag property, which filters do not compare: the etag_field it is named as is described by its field
        tag = self.etag_property if self.etag_field else None
        properties = {name: value for name, value in schema["properties"].items() if name in queryables and name != tag}
        # the queryables the features serve no property of, annotated by query() or left out of the fields:
        # described by their field, after the served ones
        if missing := [name for name in queryables if name not in properties]:
            fields = self.queryable_fields(request, self.query(request, CRS84))
            for position, name in enumerate(missing, start=len(schema["properties"]) + 1):
                props = properties[name] = self.field_json_schema(name, fields[name])
                props["x-ogc-propertySeq"] = position
                if name == (self.id_field or self.opts.pk.name):
                    props["x-ogc-role"] = "id"
        for props in properties.values():
            if (geom_format := props.get("format", "")).startswith("geometry-"):
                geojson_type = GEOJSON_SCHEMAS.get(geom_format.removeprefix("geometry-"), "Geometry")
                # $ref is not in the standard anymore, but old clients (QGIS < 4.4) still rely on it: it could be
                # dropped in the future
                props["$ref"] = f"https://geojson.org/schema/{geojson_type}.json"
        return {
            "$schema": schema["$schema"],
            "type": "object",
            "title": self.title,
            "properties": properties,
            "additionalProperties": False,
        }

    def queryset_to_featurecollection(
        self,
        request: HttpRequest,
        qs: QuerySet,
        *,
        number_matched: int | None = None,
        links: list[OAPIFLink] | None = None,
        crs: CRS = CRS84,
        profile: Profile | None = None,
    ) -> FeatureCollection:
        """
        Convert a queryset (as produced by `query()`, in `crs`) to a FeatureCollection in a GeoJSON `profile`, by
        default a JSON-FG one when it has curves, which GeoJSON cannot carry: they are left out of GeoJSON, unless
        `linearize()` made lines of them. `number_matched` defaults to the number of features returned, for a
        queryset that is not a page of a larger one.
        """
        # JSON-FG as asked for, or for a column of curves, and for a column of any geometry from its first curve
        as_jsonfg = profile is Profile.JSONFG if profile else self.curved
        if as_jsonfg:
            FeatureSchema = self.get_jsonfg_feature_output_schema(request)
        else:
            FeatureSchema = self.get_feature_output_schema(request)
        features = []
        curves = self.curved
        # the boxes of the geometries, taken as they are read, so that the collection one takes no extra
        # query, nor reprojecting them all again
        boxes = []
        # a feature is made of each geometry as it is read, and the geometry dropped: kept to the end of the page,
        # the lists of their coordinates would have the garbage collector go through them over and over
        for obj in qs:
            geometry = self._geometry_of(obj, boxes)
            if geometry is not None and not jsonfg.is_geojson(geometry):
                if not profile and not as_jsonfg:
                    # the page is JSON-FG after all: made again, of the rows the queryset keeps
                    return self.queryset_to_featurecollection(
                        request, qs, number_matched=number_matched, links=links, crs=crs, profile=Profile.JSONFG
                    )
                curves = True
            if as_jsonfg:
                features.append(self._jsonfg_feature(FeatureSchema, obj, geometry, crs))
            else:
                features.append(self._feature(FeatureSchema, obj, geometry))
        bbox = None
        if boxes:
            xmins, ymins, xmaxs, ymaxs = zip(*boxes)
            bbox = (min(xmins), min(ymins), max(xmaxs), max(ymaxs))
        members = {
            "type": "FeatureCollection",
            "bbox": bbox,
            "numberReturned": len(features),
            "numberMatched": len(features) if number_matched is None else number_matched,
            "links": links or [],
        }
        if as_jsonfg:
            return JsonFgFeatureCollection[FeatureSchema].model_construct(
                **members, **self._jsonfg_document(curves, crs), features=features
            )
        return FeatureCollection[FeatureSchema].model_construct(**members, features=features)

    def get_arrow_properties_schema(self, properties_schema: type[Schema]) -> tuple["pa.Schema", dict[str, str]]:
        """
        Arrow schema of the feature properties, derived from their types so that every page of a collection
        shares one, and where the values of each column come from: "python" for the types Arrow has, "json"
        for the others, written as in the GeoJSON, and "json_text" for the ones written as JSON text.
        """
        fields = []
        sources = {}
        for name, field in properties_schema.model_fields.items():
            annotation = field.annotation
            # a nullable property is the union of its type and None
            if (
                get_origin(annotation) in (Union, UnionType)
                and len(optional := [arg for arg in get_args(annotation) if arg is not NoneType]) == 1
            ):
                annotation = optional[0]
            if (arrow_type := ARROW_TYPES.get(annotation)) is not None:
                fields.append(pa.field(name, arrow_type))
                sources[name] = "python"
            elif (arrow_type := JSON_SCHEMA_ARROW_TYPES.get(json_schema_type(annotation))) is not None:
                fields.append(pa.field(name, arrow_type))
                sources[name] = "json"
            else:
                fields.append(pa.field(name, pa.string(), metadata=JSON_TEXT_METADATA))
                sources[name] = "json_text"
        return pa.schema(fields), sources

    def queryset_to_arrow_stream(self, request: HttpRequest, qs: QuerySet, crs: CRS):
        """Convert a queryset (as produced by `query()`) to a pyarrow Table with a GeoArrow-WKB geometry column."""

        PropertiesSchema = self.get_feature_properties_schema(request)
        schema, sources = self.get_arrow_properties_schema(PropertiesSchema)
        from_json = {name for name, source in sources.items() if source != "python"}
        rows = list(qs)
        properties = []
        for row in rows:
            instance = PropertiesSchema.from_orm(row)
            dumped = instance.model_dump(context={"etag_suffix": etag_suffix(Representation.ARROW, crs)})
            values = {name: str(value) if isinstance(value, UUID) else value for name, value in dumped.items()}
            if from_json:
                for name, value in instance.model_dump(mode="json", include=from_json).items():
                    as_text = sources[name] == "json_text" and value is not None
                    values[name] = json.dumps(value, ensure_ascii=False) if as_text else value
            properties.append(values)
        table = pa.Table.from_pylist(properties, schema=schema)

        if self.geometry_field:
            # the type has to be spelled out: a page whose geometries are all null would infer as null
            geometries = pa.array(
                [bytes(wkb) if (wkb := getattr(row, "_oapif_geometry", None)) else None for row in rows],
                type=pa.binary(),
            )
            table = table.append_column(
                "geometry",
                # query() has already reprojected the geometries, so tag the crs that was asked for
                ga.with_crs(ga.as_wkb(geometries), crs.auth_code()),
            )

        stream = pa.BufferOutputStream()
        with pa.ipc.new_stream(stream, table.schema) as writer:
            writer.write_table(table)
        return stream

    def model_to_feature(
        self, request: HttpRequest, obj: M, *, crs: CRS = CRS84, profile: Profile | None = None
    ) -> Feature:
        """
        Convert a row (as produced by `query()`, in `crs`) to a Feature in a GeoJSON `profile`, by default a JSON-FG
        one for a curve.
        """
        geometry = self._geometry_of(obj)
        if self._is_jsonfg([geometry], profile):
            schema = self.get_jsonfg_feature_output_schema(request, root=True)
            members = self._jsonfg_document(self._has_curves([geometry]), crs)
            return self._jsonfg_feature(schema, obj, geometry, crs, **members)
        return self._feature(self.get_feature_output_schema(request), obj, geometry)

    def _feature_id(self, obj: M) -> str:
        """The id of the feature of a row: the value of `id_field`, or the primary key."""
        return str(getattr(obj, self.id_field or "pk"))

    def _geometry_of(self, obj: M, bounds: list | None = None) -> dict | None:
        wkb = getattr(obj, "_oapif_geometry", None)
        return jsonfg.loads(bytes(wkb), bounds) if wkb else None

    def _has_curves(self, geometries: list[dict | None]) -> bool:
        """
        Whether features have curves, which GeoJSON cannot carry: those of a column of curves, even the ones
        without arcs, like a CurvePolygon of straight rings, do.
        """
        return self.curved or any(geometry is not None and not jsonfg.is_geojson(geometry) for geometry in geometries)

    def _is_jsonfg(self, geometries: list[dict | None], profile: Profile | None) -> bool:
        """Whether features are served as JSON-FG: in the profile asked for, and by default when they have curves."""
        return profile is Profile.JSONFG if profile else self._has_curves(geometries)

    def _jsonfg_document(self, curves: bool, crs: CRS) -> dict:
        """
        The members of a JSON-FG document of features, with `curves` or not, which declares its classes and the CRS
        of "place".
        """
        conforms_to = [jsonfg.CORE, jsonfg.CIRCULAR_ARCS] if curves else [jsonfg.CORE]
        return {"conformsTo": conforms_to, "coordRefSys": crs.uri()}

    def _feature(self, schema: type[Feature], obj: M, geometry: dict | None) -> Feature:
        # a GeoJSON reader gets no geometry rather than a curve it does not know
        if geometry is not None and not jsonfg.is_geojson(geometry):
            geometry = None
        return schema(type="Feature", id=self._feature_id(obj), geometry=geometry, properties=obj)

    def _jsonfg_feature(
        self, schema: type[JsonFgFeature], obj: M, geometry: dict | None, crs: CRS, **members
    ) -> JsonFgFeature:
        """
        A feature of JSON-FG, which gives a geometry that GeoJSON has, in CRS84, in "geometry", and any other in
        "place", "geometry" being then null.
        """
        if geometry is None or (crs == CRS84 and jsonfg.is_geojson(geometry)):
            place = None
        else:
            geometry, place = None, geometry
        return schema(
            type="Feature", id=self._feature_id(obj), geometry=geometry, place=place, properties=obj, **members
        )

    def validate_feature_input_or_raise(self, request: HttpRequest, feature: Feature) -> Feature:
        schema = self.get_feature_input_schema(request)
        return self.validate_feature_or_raise(request, schema, feature)

    def validate_feature_patch_or_raise(self, request: HttpRequest, feature: FeaturePatch) -> FeaturePatch:
        schema = self.get_feature_patch_schema(request)
        return self.validate_feature_or_raise(request, schema, feature)

    def validate_feature_or_raise[T: Feature | FeaturePatch](
        self, request: HttpRequest, schema: type[T], feature: T
    ) -> T:
        try:
            validated = schema.model_validate(feature)
            validated.__pydantic_fields_set__ = feature.__pydantic_fields_set__.copy()
            return validated
        except PydanticValidationError as e:
            errors = e.errors()
            geometry = getattr(feature, "geometry", None)
            if self.curved and geometry is not None and geometry.type in jsonfg.GEOJSON_TYPES:
                # the linearization of a curve, as a GeoJSON client writes back what it read, which would replace
                # the arcs with segments: said once, instead of as the fields of the curve it lacks
                errors = [error for error in errors if error["loc"][:1] != ("geometry",)]
                errors.append({
                    "type": "curve_expected",
                    "loc": ("geometry",),
                    "msg": f'This collection stores curves, not a {geometry.type}: send the curve in "place", as '
                    "JSON-FG does",
                    "input": geometry.model_dump(),
                })
            for error in errors:
                error["loc"] = ("body", "feature", *error["loc"])
                # an exception raised by a validator is left in the context, where it would not serialize:
                # ninja turns it into its message for its own errors, and so must this
                if isinstance(error.get("ctx", {}).get("error"), Exception):
                    error["ctx"]["error"] = str(error["ctx"]["error"])
            raise ValidationError(errors)  # type: ignore


class AllowAnyCollection[M: Model](OapifCollection):
    """Allows full access to everyone."""

    def has_view_permission(self, _request: HttpRequest, _obj: M | None = None) -> bool:
        return True

    def has_add_permission(self, _request: HttpRequest, _obj: M | None = None) -> bool:
        return True

    def has_change_permission(self, _request: HttpRequest, _obj: M | None = None) -> bool:
        return True

    def has_delete_permission(self, _request: HttpRequest, _obj: M | None = None) -> bool:
        return True


class AuthenticatedCollection[M: Model](OapifCollection):
    """Allows full access to authenticated users only."""

    def has_view_permission(self, request: HttpRequest, _obj: M | None = None) -> bool:
        return bool(request.user and request.user.is_authenticated)

    def has_add_permission(self, request: HttpRequest, _obj: M | None = None) -> bool:
        return bool(request.user and request.user.is_authenticated)

    def has_change_permission(self, request: HttpRequest, _obj: M | None = None) -> bool:
        return bool(request.user and request.user.is_authenticated)

    def has_delete_permission(self, request: HttpRequest, _obj: M | None = None) -> bool:
        return bool(request.user and request.user.is_authenticated)


class AuthenticatedOrReadOnlyCollection[M: Model](AuthenticatedCollection):
    """Allows full access to authenticated users only, but allows readonly access to everyone."""

    def has_view_permission(self, _request: HttpRequest, _obj: M | None = None) -> bool:
        return True


def geometry_format(field: GeometryField) -> str:
    """The format of a geometry property, by the type of its column: `geometry-point`, or `geometry-any`."""
    geom_type = field.geom_type.lower().removesuffix("m").removesuffix("z")
    return f"geometry-{'any' if geom_type == 'geometry' else geom_type}"


def flatten_types(props: dict, annotation, required: bool) -> None:
    """
    Describe a property by the type it is served as. pydantic writes an optional field as a union of its type and
    null, which the required properties tell already, and a decimal as a number or a string: Part 5 wants a type
    for every property, and QGIS makes no field of one without.
    """
    if not (types := props.get("anyOf")):
        return
    if not required:
        types = [member for member in types if member != {"type": "null"}]
    if len(types) > 1:
        served = TypeAdapter(annotation).json_schema(mode="serialization")
        types = [member for member in served.get("anyOf", [served]) if member != {"type": "null"}]
    if len(types) == 1:
        del props["anyOf"]
        props.update(types[0])


def describe_field(field: ModelField, props: dict, annotation) -> None:
    """Complete the schema of a property with what its field tells: its choices, its format and its bounds."""
    # the items of an array, described as its base field: ninja types an ArrayField as a list of anything
    # (vitalik/django-ninja#1759 would type its items). The array a field generates too, and those an annotation
    # outputs, whose base field is bound to no model. Typed as ninja's TYPES type the internal type of the base field,
    # left as they are for another, such as a field registered by its class, and with a single type, never null, as
    # the properties are
    array = getattr(field, "output_field", field)
    if array.get_internal_type() == "ArrayField" and (item_type := TYPES.get(array.base_field.get_internal_type())):
        props["items"] = TypeAdapter(item_type).json_schema(schema_generator=NinjaGenerateJsonSchema)
        flatten_types(props["items"], item_type, required=False)
        describe_field(array.base_field, props["items"], item_type)
    # the choices as an inline codelist, in the "codelist-inline" profile of Part 5: a schema for each, its value as
    # it is served as its "const", and its label as its "title", left lazy for the schema to be dumped in the language
    # of the request, and a string, which JSON Schema wants and Django leaves a label as it is given
    if choices := field.flatchoices:
        adapter = TypeAdapter(annotation)
        props["oneOf"] = [
            {"const": adapter.dump_python(value, mode="json"), "title": lazystr(label)} for value, label in choices
        ]
    # the formats of JSON Schema, files being served as the path their storage gives, and IP addresses
    # instead of pydantic's own format, which JSON Schema has none of for both versions
    if isinstance(field, URLField):
        props["format"] = "uri"
    elif isinstance(field, EmailField):
        props["format"] = "email"
    elif isinstance(field, FileField):
        props["format"] = "uri-reference"
    elif isinstance(field, GenericIPAddressField):
        if ip_format := {"ipv4": "ipv4", "ipv6": "ipv6"}.get(field.protocol.lower()):
            props["format"] = ip_format
        else:
            props.pop("format", None)
    # the strictest bounds, the validators of integers including the range of their column
    if props.get("type") in ("integer", "number"):
        if minimums := limit_values(field.validators, MinValueValidator):
            props["minimum"] = max(minimums)
        if maximums := limit_values(field.validators, MaxValueValidator):
            props["maximum"] = min(maximums)
    if props.get("type") == "string":
        if minimums := limit_values(field.validators, MinLengthValidator):
            props["minLength"] = max(minimums)
        if maximums := limit_values(field.validators, MaxLengthValidator):
            props["maxLength"] = min(maximums)
        # JSON Schema takes a single pattern, and no flags: the one of URLs, which ignores case, is left out
        patterns = [
            v.regex.pattern
            for v in field.validators
            if isinstance(v, RegexValidator) and not v.inverse_match and not v.regex.flags & ~re.UNICODE
        ]
        if len(patterns) == 1:
            props["pattern"] = json_schema_pattern(patterns[0])


class AnonReadOnlyCollection[M: Model](OapifCollection):
    """Reuses all Django permissions for a given model, but allows readonly access to everyone."""

    def has_view_permission(self, _request: HttpRequest, _obj: M | None = None) -> bool:
        return True
