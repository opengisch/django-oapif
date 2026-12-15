# Collections

Each model registered with `OAPIF` is served as a collection of features: its rows are the features, its
geometry field their geometry, and its other fields their properties.

## Registering models

`register_collection` takes a model, or a list of models, and the class that serves them, which defaults to
[`OapifCollection`](../api.md#django_oapif.OapifCollection):

```python
from django_oapif import OAPIF, AnonReadOnlyCollection

from .models import Building, Parcel, Road

oapif = OAPIF()

oapif.register_collection(Building)
oapif.register_collection([Parcel, Road], AnonReadOnlyCollection)
```

To configure a collection, subclass `OapifCollection`, or one of the classes of
[permissions](permissions.md), and register it with the `register` decorator:

```python
from django_oapif import OapifCollection


@oapif.register(Building)
class BuildingCollection(OapifCollection):
    id = "buildings"
    title = "Buildings"
    description = "The buildings of the city"
    fields = ("name", "height", "roof")
    readonly_fields = ("height",)
    ordering = ("name",)
```

A model can be registered more than once, as long as each collection has an `id` of its own: to serve a subset
of its fields, for instance.

## Options

| Attribute                 | Default                                                          | Description                                                                                                                                                   |
|---------------------------|------------------------------------------------------------------|---------------------------------------------------------------------------------------------------------------------------------------------------------------|
| `id`                      | the model label in lower case, `my_app.building`                 | The identifier of the collection in the URLs: `/collections/{id}/items`.                                                                                      |
| `title`                   | the model label, `my_app.Building`                               | The title of the collection.                                                                                                                                  |
| `description`             | none                                                             | The description of the collection.                                                                                                                            |
| `geometry_field`          | the geometry field of the model                                  | The field of the feature geometries. `None` serves the collection without geometry.                                                                           |
| `fields`                  | every field of the model, but the geometry and reverse relations | The fields served as properties, in this order.                                                                                                               |
| `readonly_fields`         | none                                                             | Fields that are served, but not accepted in writes.                                                                                                           |
| `exclude`                 | none                                                             | Fields that are not served.                                                                                                                                   |
| `ordering`                | the model `Meta.ordering`, then the primary key                  | The order of the features.                                                                                                                                    |
| `linearization_tolerance` | none, 32 segments a quarter of a circle                          | The largest distance between an arc and its segments when [curves are linearized](../fields/geometries.md#linearized-curves), in the unit of the storage CRS. |
| `id_field`                | the primary key                                                  | A read-only field, not a relation and not null, served as the [feature id](#feature-ids-and-entity-tags) instead of the primary key.                          |
| `etag_field`              | none                                                             | A char, text, UUID or integer field, whose value makes the [entity tags](#feature-ids-and-entity-tags) of a feature, which writes send in `If-Match`.         |
| `etag_property`           | `etag`                                                           | With `etag_field`, the read-only property that serves the [entity tag](#feature-ids-and-entity-tags) of a feature, in each representation.                    |
| `if_match_required`       | `False`                                                          | With `etag_field`, which it takes, writes without `If-Match` are refused with a `428 Precondition Required`.                                                  |

A model with several geometry fields has to name one in `geometry_field`, and cannot be registered
otherwise. The [fields](../fields/index.md) pages describe how each kind of field is served.

The primary key completes the ordering of the model so that pages of features never overlap, nor skip one: an
`ordering` set on the collection is taken as it is, and should end with a unique field as well.

## Hooks

The methods of `OapifCollection` can be overridden to adapt a collection to each request, the way those of
Django's `ModelAdmin` are:

| Method                                                                          | Returns                                                                                                       |
|---------------------------------------------------------------------------------|---------------------------------------------------------------------------------------------------------------|
| `get_queryset(request)`                                                         | The rows it serves, changes and deletes, computes its extent from, and that foreign keys to it may reference. |
| `get_fields(request, obj=None)`                                                 | The fields served as properties, `fields` by default.                                                         |
| `get_exclude(request, obj=None)`                                                | The fields not served, `exclude` by default.                                                                  |
| `get_readonly_fields(request, obj=None)`                                        | Not written: `readonly_fields`, generated fields and files; `id_field` and `etag_field` whatever it returns.  |
| `get_ordering(request)`                                                         | The order of the features.                                                                                    |
| `resolve_item_id(request, item_id)`                                             | The `id_field` value, or the key, of the row an item id stands for, in a URL or a foreign key: the id itself. |
| `get_related_queryset(request, field)`                                          | The rows a [foreign key](../fields/foreign-keys.md) without the reference role may take, all by default.      |
| `get_queryables(request)`                                                       | The properties the features can be [filtered](filtering.md#queryables) on.                                    |
| `save_model(request, obj, change)`                                              | Saves a created or changed row.                                                                               |
| `delete_model(request, obj)`                                                    | Deletes a row.                                                                                                |
| `check_if_match(request, obj, etags)`                                           | Nothing: raises a `412` when `If-Match` misses the [entity tag](#feature-ids-and-entity-tags) of `obj`.       |
| `has_view_permission(request, obj=None)`, and the add, change and delete ones   | See [permissions](permissions.md).                                                                            |
| `storage_crs()`, `supported_crs()`                                              | See [coordinate reference systems](crs.md).                                                                   |

For instance, to serve each user their own features only, and to record who created one:

```python
@oapif.register(Observation)
class ObservationCollection(OapifCollection):
    readonly_fields = ("author",)

    def get_queryset(self, request):
        return super().get_queryset(request).filter(author=request.user)

    def save_model(self, request, obj, change):
        if not change:
            obj.author = request.user
        super().save_model(request, obj, change)
```

The [API reference](../api.md#django_oapif.OapifCollection) lists them all.

## Feature ids and entity tags

A collection whose rows are replaced, such as versions, where a change saves a copy of the row under a key of its own,
can serve its features by a field that the versions share, `id_field`, and tag each with a field that each version has
of its own, `etag_field`, so that a client keeps the feature it edits, and does not overwrite a newer version unseen:

```python
@oapif.register(Parcel)
class ParcelCollection(OapifCollection):
    id_field = "object_id"
    etag_field = "version_id"
    if_match_required = True

    def get_queryset(self, request):
        return super().get_queryset(request).filter(current=True)
```

- The `id` of a feature is the value of `id_field`, as a string. `/items/{featureId}` looks it up in `get_queryset()`,
  after [`resolve_item_id()`](#hooks). The collection must keep its values unique there: they are not checked, and a
  duplicate makes `/items/{featureId}` fail. The `Location` of a created feature gives it, and the
  [schema](../fields/index.md#schema) gives the property the `id` role. It is read-only: the model or `save_model()`
  gives it to a feature created, and a `PUT` leaving it out keeps it.
- A [foreign key](../fields/foreign-keys.md) to a model whose collections have an `id_field` is served as that field of
  the row it references, written as it, and filtered by it.
- The value of `etag_field` makes the entity tag of a feature in each of its representations, which RFC 9110 requires to
  differ, as their bytes do: `<value>.<format>.<crs>`, then `.linear` for GeoJSON asked for with `linearize=true`. The
  format is `geojson`, `jsonfg`, `arrow` or `html`, and the CRS that of the coordinates of the response, the one asked
  for with `crs`: `crs84` for CRS84, the default, or the code of an EPSG CRS, such as `2056`. A UUID read in JSON-FG in
  the default CRS is tagged `"7f3c9a2e-….jsonfg.crs84"`, and in GeoJSON in EPSG:2056 with its curves linearized
  `"7f3c9a2e-….geojson.2056.linear"`. The HTML page is tagged by the CRS asked for too, in which it reads its features,
  and never linearizes them. The tag is in the `ETag` header of a `GET` of the feature and of the response to a `POST`,
  `PUT` or `PATCH`, strong and quoted, and of its HTML page, weak, `W/"…"`, as its links echo the URL it is asked with,
  whose other parameters change its bytes too. It is in the property `etag_property`, `etag` by default, of every
  feature, those of `/items` too, as the header of the same representation has it. That property is a string, read-only,
  served whatever `fields` and `exclude` leave out, and the schema gives it the `etag` role, which is no role of
  [Part 5](https://docs.ogc.org/is/23-058r2/23-058r2.html) but a proposal, for a client to find it. It is refused in
  writes, as the other read-only properties are. The tag tells apart the format, the CRS and the linearization only: a
  collection whose `get_fields()` or `get_exclude()` serve other properties to other requests, such as to other users,
  sends other bytes under the same tag.
- The `etag_field` keeps its own property, read-only, with its value and no role, unless `etag_property` is named as it,
  which then serves the tag in its place, and is described as the field in the [queryables](filtering.md#queryables),
  which filters compare with the value. No other field may be named as `etag_property`. The `etag_field` is a char,
  text, UUID or integer field, which the header and the property write alike, that cannot be null, and whose values are
  of the characters of an entity tag, printable ASCII but `"`: a header cannot quote a `"`, nor carry a line break, and
  sends other characters encoded, which no `If-Match` gives back. Nor does a value `*` match its own tags, such as
  `"*.geojson.crs84"`, kept apart from the wildcard.
- A `PUT`, `PATCH` or `DELETE` with an `If-Match` header is refused with a `412 Precondition Failed` when none of its
  entity tags is one of the feature, in any of its representations, nor the bare `*`: the feature has changed since the
  client read it. The tag of any representation a client read, in any CRS, linearized or not, matches its write in
  GeoJSON, and so does a tag that ends in no suffix, taken as the value of `etag_field` itself: a value that ends like
  one, such as `v1.html.2056`, is sent with its suffix, as the server serves it, `"v1.html.2056.geojson.crs84"`, or is
  read as `v1`. A weak tag, `W/"…"`, matches as its strong one: compression, as Django's `GZipMiddleware` or nginx's
  `gzip` apply it, weakens the `ETag` of a response. Apache's `mod_deflate` appends `-gzip` to the tag instead, which no
  feature then matches, unless `DeflateAlterETag NoChange` keeps it. `"*"`, an ordinary tag, does not match as the
  wildcard. A collection without `etag_field`, whose features have no entity tag, refuses any `If-Match` but `*`, as RFC
  9110 does: the tag of the client is none the server gave. With `if_match_required`, which takes an `etag_field`, a
  write without the header is refused with a `428 Precondition Required`. The header is evaluated once the feature is
  found and the write allowed, a `404` or a `403` coming first, and before the content is read.
- [`check_if_match()`](#hooks) evaluates the header, with its tags unquoted, a weak one as its strong one, and without
  the suffix of their representation: the values of `etag_field` they are made of, which an override compares too. But
  `"*"`, and a tag of a value `*`, stay quoted, and `["*"]` is the bare `*`. A write runs in a transaction from the
  lookup of its feature to its save, in which the default locks the row before it compares its tag: of two writes with
  the same tag, the second waits for the first, then is refused. A view that PostgreSQL cannot lock a row of, one that
  joins, groups or unites, such as those QGIS projects edit through with `INSTEAD OF` triggers, takes an advisory lock
  of its key instead, which the writes of the API wait for, but not the others. An override can refuse a write by an
  exception of its own, and takes the locks it needs itself: the lookup takes none, which would come before those of
  `save_model()`.

This follows the optimistic locking with entity tags of
[Part 4](https://docs.ogc.org/DRAFTS/20-002r1.html), but for where a client gets the tags: among the properties of the
features it reads, rather than from a `GET` of each.
