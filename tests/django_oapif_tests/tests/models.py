import logging
import uuid

from django.contrib.gis.db import models
from django.contrib.postgres.fields import ArrayField
from django.core.validators import MaxValueValidator, MinLengthValidator, MinValueValidator, RegexValidator

# lazy, as in real models: the verbose names become the titles of the schema, which has to render them
from django.utils.translation import gettext_lazy as _

logger = logging.getLogger(__name__)


class BaseModelWithTenFields(models.Model):
    class Meta:
        abstract = True

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    field_bool = models.BooleanField(default=True)
    field_int = models.IntegerField(null=True, blank=True)
    field_str_0 = models.CharField(max_length=255, verbose_name=_("Field 0"), null=True, blank=True)
    field_str_1 = models.CharField(max_length=255, verbose_name=_("Field 1"), null=True, blank=True)
    field_str_2 = models.CharField(max_length=255, verbose_name=_("Field 2"), null=True, blank=True)
    field_str_3 = models.CharField(max_length=255, verbose_name=_("Field 3"), null=True, blank=True)
    field_str_4 = models.CharField(max_length=255, verbose_name=_("Field 4"), null=True, blank=True)
    field_str_5 = models.CharField(max_length=255, verbose_name=_("Field 5"), null=True, blank=True)
    field_str_6 = models.CharField(max_length=255, verbose_name=_("Field 6"), null=True, blank=True)
    field_str_7 = models.CharField(max_length=255, verbose_name=_("Field 7"), null=True, blank=True)
    field_str_8 = models.CharField(max_length=255, verbose_name=_("Field 8"), null=True, blank=True)
    field_str_9 = models.CharField(max_length=255, verbose_name=_("Field 9"), null=True, blank=True)


class Point_2056_10fields(BaseModelWithTenFields):
    geom = models.PointField(srid=2056, verbose_name=_("Geometry"))


class NoGeom_10fields(BaseModelWithTenFields):
    pass


class NoGeom_100fields(BaseModelWithTenFields):
    field_str_10 = models.CharField(max_length=255, verbose_name=_("Field 0"), null=True, blank=True)
    field_str_11 = models.CharField(max_length=255, verbose_name=_("Field 1"), null=True, blank=True)
    field_str_12 = models.CharField(max_length=255, verbose_name=_("Field 2"), null=True, blank=True)
    field_str_13 = models.CharField(max_length=255, verbose_name=_("Field 3"), null=True, blank=True)
    field_str_14 = models.CharField(max_length=255, verbose_name=_("Field 4"), null=True, blank=True)
    field_str_15 = models.CharField(max_length=255, verbose_name=_("Field 5"), null=True, blank=True)
    field_str_16 = models.CharField(max_length=255, verbose_name=_("Field 6"), null=True, blank=True)
    field_str_17 = models.CharField(max_length=255, verbose_name=_("Field 7"), null=True, blank=True)
    field_str_18 = models.CharField(max_length=255, verbose_name=_("Field 8"), null=True, blank=True)
    field_str_19 = models.CharField(max_length=255, verbose_name=_("Field 9"), null=True, blank=True)
    field_str_20 = models.CharField(max_length=255, verbose_name=_("Field 0"), null=True, blank=True)
    field_str_21 = models.CharField(max_length=255, verbose_name=_("Field 1"), null=True, blank=True)
    field_str_22 = models.CharField(max_length=255, verbose_name=_("Field 2"), null=True, blank=True)
    field_str_23 = models.CharField(max_length=255, verbose_name=_("Field 3"), null=True, blank=True)
    field_str_24 = models.CharField(max_length=255, verbose_name=_("Field 4"), null=True, blank=True)
    field_str_25 = models.CharField(max_length=255, verbose_name=_("Field 5"), null=True, blank=True)
    field_str_26 = models.CharField(max_length=255, verbose_name=_("Field 6"), null=True, blank=True)
    field_str_27 = models.CharField(max_length=255, verbose_name=_("Field 7"), null=True, blank=True)
    field_str_28 = models.CharField(max_length=255, verbose_name=_("Field 8"), null=True, blank=True)
    field_str_29 = models.CharField(max_length=255, verbose_name=_("Field 9"), null=True, blank=True)
    field_str_30 = models.CharField(max_length=255, verbose_name=_("Field 0"), null=True, blank=True)
    field_str_31 = models.CharField(max_length=255, verbose_name=_("Field 1"), null=True, blank=True)
    field_str_32 = models.CharField(max_length=255, verbose_name=_("Field 2"), null=True, blank=True)
    field_str_33 = models.CharField(max_length=255, verbose_name=_("Field 3"), null=True, blank=True)
    field_str_34 = models.CharField(max_length=255, verbose_name=_("Field 4"), null=True, blank=True)
    field_str_35 = models.CharField(max_length=255, verbose_name=_("Field 5"), null=True, blank=True)
    field_str_36 = models.CharField(max_length=255, verbose_name=_("Field 6"), null=True, blank=True)
    field_str_37 = models.CharField(max_length=255, verbose_name=_("Field 7"), null=True, blank=True)
    field_str_38 = models.CharField(max_length=255, verbose_name=_("Field 8"), null=True, blank=True)
    field_str_39 = models.CharField(max_length=255, verbose_name=_("Field 9"), null=True, blank=True)
    field_str_40 = models.CharField(max_length=255, verbose_name=_("Field 0"), null=True, blank=True)
    field_str_41 = models.CharField(max_length=255, verbose_name=_("Field 1"), null=True, blank=True)
    field_str_42 = models.CharField(max_length=255, verbose_name=_("Field 2"), null=True, blank=True)
    field_str_43 = models.CharField(max_length=255, verbose_name=_("Field 3"), null=True, blank=True)
    field_str_44 = models.CharField(max_length=255, verbose_name=_("Field 4"), null=True, blank=True)
    field_str_45 = models.CharField(max_length=255, verbose_name=_("Field 5"), null=True, blank=True)
    field_str_46 = models.CharField(max_length=255, verbose_name=_("Field 6"), null=True, blank=True)
    field_str_47 = models.CharField(max_length=255, verbose_name=_("Field 7"), null=True, blank=True)
    field_str_48 = models.CharField(max_length=255, verbose_name=_("Field 8"), null=True, blank=True)
    field_str_49 = models.CharField(max_length=255, verbose_name=_("Field 9"), null=True, blank=True)
    field_str_50 = models.CharField(max_length=255, verbose_name=_("Field 0"), null=True, blank=True)
    field_str_51 = models.CharField(max_length=255, verbose_name=_("Field 1"), null=True, blank=True)
    field_str_52 = models.CharField(max_length=255, verbose_name=_("Field 2"), null=True, blank=True)
    field_str_53 = models.CharField(max_length=255, verbose_name=_("Field 3"), null=True, blank=True)
    field_str_54 = models.CharField(max_length=255, verbose_name=_("Field 4"), null=True, blank=True)
    field_str_55 = models.CharField(max_length=255, verbose_name=_("Field 5"), null=True, blank=True)
    field_str_56 = models.CharField(max_length=255, verbose_name=_("Field 6"), null=True, blank=True)
    field_str_57 = models.CharField(max_length=255, verbose_name=_("Field 7"), null=True, blank=True)
    field_str_58 = models.CharField(max_length=255, verbose_name=_("Field 8"), null=True, blank=True)
    field_str_59 = models.CharField(max_length=255, verbose_name=_("Field 9"), null=True, blank=True)
    field_str_60 = models.CharField(max_length=255, verbose_name=_("Field 0"), null=True, blank=True)
    field_str_61 = models.CharField(max_length=255, verbose_name=_("Field 1"), null=True, blank=True)
    field_str_62 = models.CharField(max_length=255, verbose_name=_("Field 2"), null=True, blank=True)
    field_str_63 = models.CharField(max_length=255, verbose_name=_("Field 3"), null=True, blank=True)
    field_str_64 = models.CharField(max_length=255, verbose_name=_("Field 4"), null=True, blank=True)
    field_str_65 = models.CharField(max_length=255, verbose_name=_("Field 5"), null=True, blank=True)
    field_str_66 = models.CharField(max_length=255, verbose_name=_("Field 6"), null=True, blank=True)
    field_str_67 = models.CharField(max_length=255, verbose_name=_("Field 7"), null=True, blank=True)
    field_str_68 = models.CharField(max_length=255, verbose_name=_("Field 8"), null=True, blank=True)
    field_str_69 = models.CharField(max_length=255, verbose_name=_("Field 9"), null=True, blank=True)
    field_str_70 = models.CharField(max_length=255, verbose_name=_("Field 0"), null=True, blank=True)
    field_str_71 = models.CharField(max_length=255, verbose_name=_("Field 1"), null=True, blank=True)
    field_str_72 = models.CharField(max_length=255, verbose_name=_("Field 2"), null=True, blank=True)
    field_str_73 = models.CharField(max_length=255, verbose_name=_("Field 3"), null=True, blank=True)
    field_str_74 = models.CharField(max_length=255, verbose_name=_("Field 4"), null=True, blank=True)
    field_str_75 = models.CharField(max_length=255, verbose_name=_("Field 5"), null=True, blank=True)
    field_str_76 = models.CharField(max_length=255, verbose_name=_("Field 6"), null=True, blank=True)
    field_str_77 = models.CharField(max_length=255, verbose_name=_("Field 7"), null=True, blank=True)
    field_str_78 = models.CharField(max_length=255, verbose_name=_("Field 8"), null=True, blank=True)
    field_str_79 = models.CharField(max_length=255, verbose_name=_("Field 9"), null=True, blank=True)
    field_str_80 = models.CharField(max_length=255, verbose_name=_("Field 0"), null=True, blank=True)
    field_str_81 = models.CharField(max_length=255, verbose_name=_("Field 1"), null=True, blank=True)
    field_str_82 = models.CharField(max_length=255, verbose_name=_("Field 2"), null=True, blank=True)
    field_str_83 = models.CharField(max_length=255, verbose_name=_("Field 3"), null=True, blank=True)
    field_str_84 = models.CharField(max_length=255, verbose_name=_("Field 4"), null=True, blank=True)
    field_str_85 = models.CharField(max_length=255, verbose_name=_("Field 5"), null=True, blank=True)
    field_str_86 = models.CharField(max_length=255, verbose_name=_("Field 6"), null=True, blank=True)
    field_str_87 = models.CharField(max_length=255, verbose_name=_("Field 7"), null=True, blank=True)
    field_str_88 = models.CharField(max_length=255, verbose_name=_("Field 8"), null=True, blank=True)
    field_str_89 = models.CharField(max_length=255, verbose_name=_("Field 9"), null=True, blank=True)
    field_str_90 = models.CharField(max_length=255, verbose_name=_("Field 0"), null=True, blank=True)
    field_str_91 = models.CharField(max_length=255, verbose_name=_("Field 1"), null=True, blank=True)
    field_str_92 = models.CharField(max_length=255, verbose_name=_("Field 2"), null=True, blank=True)
    field_str_93 = models.CharField(max_length=255, verbose_name=_("Field 3"), null=True, blank=True)
    field_str_94 = models.CharField(max_length=255, verbose_name=_("Field 4"), null=True, blank=True)
    field_str_95 = models.CharField(max_length=255, verbose_name=_("Field 5"), null=True, blank=True)
    field_str_96 = models.CharField(max_length=255, verbose_name=_("Field 6"), null=True, blank=True)
    field_str_97 = models.CharField(max_length=255, verbose_name=_("Field 7"), null=True, blank=True)
    field_str_98 = models.CharField(max_length=255, verbose_name=_("Field 8"), null=True, blank=True)
    field_str_99 = models.CharField(max_length=255, verbose_name=_("Field 9"), null=True, blank=True)


class Line_2056_10fields(BaseModelWithTenFields):
    geom = models.LineStringField(srid=2056, verbose_name=_("Geometry"))


class Polygon_2056(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    name = models.CharField(max_length=255, verbose_name=_("Name"), null=True, blank=True)
    geom = models.MultiPolygonField(srid=2056, verbose_name=_("Geometry"))


class SecretLayer(BaseModelWithTenFields):
    geom = models.PointField(srid=2056, verbose_name=_("Geometry"))


class MandatoryField(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    text_mandatory_field = models.CharField(max_length=255, verbose_name=_("Mandatory Field"), null=False, blank=False)
    geom = models.PointField(srid=2056, verbose_name=_("Geometry"))


class Geometry_2056(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    geom = models.GeometryField(srid=2056, verbose_name=_("Geometry"))


class GeometryZ_2056(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    geom = models.GeometryField(srid=2056, dim=3, verbose_name=_("Geometry"))


class CircularStringField(models.GeometryField):
    geom_type = "CIRCULARSTRING"


class Arc_2056_10fields(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    geom = CircularStringField(srid=2056, verbose_name=_("Geometry"))


class CurvePolygonField(models.GeometryField):
    geom_type = "CURVEPOLYGON"


class CurvePolygon_2056(models.Model):
    # a column of curves, like the parcels of a cadastral survey
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    name = models.CharField(max_length=255, verbose_name=_("Name"), null=True, blank=True)
    geom = CurvePolygonField(srid=2056, verbose_name=_("Geometry"))


class Point_2056_Empty(Point_2056_10fields): ...


class LayerWithForeignKey(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    point = models.ForeignKey(Point_2056_10fields, on_delete=models.CASCADE)


class LayerWithFile(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    file = models.FileField(upload_to="foo/")


class LayerWithOrdering(models.Model):
    # a sequential pk, so that inserting in reverse makes the pk order differ from the model ordering
    class Meta:
        ordering = ["name"]

    name = models.CharField(max_length=255, verbose_name=_("Name"))


class LayerWithDate(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    date = models.DateField()
    time = models.DateTimeField()


class LayerWithVariousTypes(models.Model):
    # properties that Arrow has no type for, which the GeoArrow encoding writes as the GeoJSON does
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    data = models.JSONField(null=True)
    ip = models.GenericIPAddressField(null=True)
    amount = models.DecimalField(max_digits=6, decimal_places=2, null=True)
    delay = models.DurationField(null=True)


class LayerWithConstraints(models.Model):
    # what the schema can say of the values beyond their type
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    kind = models.CharField(max_length=10, choices=[("house", "House"), ("shed", "Shed")], default="house")
    level = models.IntegerField(choices=[(1, "Low"), (2, "High")], null=True, blank=True)
    # labelled lazily, as in real models, with labels the catalog of Django translates, the tests having none
    answer = models.CharField(
        max_length=7, choices=[("yes", _("Yes")), ("no", _("No")), ("unknown", _("Unknown"))], null=True, blank=True
    )
    score = models.IntegerField(validators=[MinValueValidator(0), MaxValueValidator(10)], default=0)
    code = models.CharField(
        max_length=5, validators=[MinLengthValidator(2), RegexValidator(r"^[A-Z]+$")], null=True, blank=True
    )
    website = models.URLField(null=True, blank=True)
    email = models.EmailField(null=True, blank=True)
    address = models.GenericIPAddressField(protocol="IPv4", null=True, blank=True)
    # the type and the choices of its items, which its base field holds
    tags = ArrayField(models.CharField(max_length=6, choices=[("old", "Old"), ("listed", "Listed")]), default=list)


class Versioned(models.Model):
    # a feature kept in versions, as a cadastral survey keeps them: a change saves a copy of the row, under a key and a
    # tag of its own, while the feature is the object that its versions share
    feature = models.UUIDField(default=uuid.uuid4)
    tag = models.UUIDField(default=uuid.uuid4)
    current = models.BooleanField(default=True)
    name = models.CharField(max_length=255, null=True, blank=True)


class LayerWithVersionedReference(models.Model):
    # a key to a version, served as the feature it is a version of
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    versioned = models.ForeignKey(Versioned, null=True, blank=True, on_delete=models.CASCADE)
