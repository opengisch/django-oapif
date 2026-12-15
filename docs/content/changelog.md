# Changelog

## 2.0.0rc1

First release candidate of django-oapif 2.0. It adds GeoArrow output and JSON-FG curves, fixes a permission check on delete, and changes several behaviours that clients or projects may rely on: read [upgrading from 1.x](#upgrading-from-1x) before trying it, and [from 2.0.0-beta1](#upgrading-from-200-beta1) for curves and choices.

pip only installs it when asked for:

```bash
pip install "django-oapif==2.0.0rc1"
```

Please report anything that breaks in the [issues](https://github.com/opengisch/django-oapif/issues).

### Security

- **Deleting a feature now requires the delete permission.** 1.x checked the view permission, so anyone who could read a feature could also delete it. Upgrade, or check your permissions on 1.x if deleting matters to you.
- **The extent of a collection no longer covers the features its [`get_queryset()`](usage/collections.md#hooks) hides.** 1.x and the 2.0 betas computed it from every row of the model, so a collection serving each user their own features gave them the extent of everyone's, whose corners can be the coordinates of someone else's feature. Upgrade if that matters to you.
- **A `POST` no longer overwrites the feature whose id it carries.** 1.x and the 2.0 betas saved it over that feature when the primary key has no default, like the `id` Django gives a model, so anyone who could add features could change any of them, even those they could not see. It is now refused with a `409 Conflict`, instead of a server error when the key has a default, such as a UUID. Upgrade, or on 1.x give the add permission only to users who may change every feature.
- **A [foreign key](fields/foreign-keys.md) can no longer reference a feature that [`get_queryset()`](usage/collections.md#hooks) hides from the user.** 1.x and the 2.0 betas accepted the key of any row of the referenced model, so a user could link a feature to someone else's, in a collection serving each user their own features, and tell from a `201` or a `422` which keys exist. Upgrade if that matters to you.
- **A write with a session needs the CSRF token of Django, with the default `auth` too.** 1.x and the 2.0 betas ran no authentication when `OAPIF()` was given no `auth`, so they skipped the check of `DjangoAuth`, and a page could make the browser of a logged-in user write features as that user. The default `SameSite=Lax` of the session cookie kept other sites out, but not the pages of the same site, such as another subdomain. Upgrade, or on 1.x pass `auth=[DjangoAuth()]`. A page of the site that writes with the session must send the token, as Django forms do.

### Upgrading from 2.0.0-beta1

- **The JSON-FG profiles are written with their URIs in the OGC register**, such as `http://www.opengis.net/def/profile/OGC/0/jsonfg`, in the links and the `Link` headers, instead of with `ogc`, as the 2.0 betas wrote them. Requests may still use either. QGIS 4.2 and earlier only know them with `ogc`, and no longer list JSON-FG among the formats of a collection: a layer asks for it with `profile=jsonfg` in its URL instead.
- **Curves are no longer served in `geometry`**, which GeoJSON does not allow, and which GeoJSON readers such as QGIS dropped. A request for them in GeoJSON is refused with a `406`, which links them in JSON-FG, with the curves in `place`, and in GeoJSON, linearized: ask for one or the other with `profile=jsonfg` or `linearize=true`. QGIS 3 asks for the linearized curves with `?linearize=true` in the URL of its connection. The features without curves are unchanged. See [curves](fields/geometries.md#curves).
- **The choices of a field are given as an inline codelist**, a `oneOf` with the `const` of each value and its label as `title`, instead of the `enum` the betas gave since 2.0.0-beta2, without the labels. Read the values from the `const` of each schema of the `oneOf`. See [choices](fields/index.md#choices).
- **The entity tags of an `etag_field` name their representation**: its format, the CRS of its coordinates, and the linearization of its curves, as in `"<value>.geojson.crs84"`, `"<value>.jsonfg.2056"` or `"<value>.geojson.2056.linear"`, as RFC 9110 requires of representations whose bytes differ: in the `ETag` header, weak for the HTML page of a feature, and in a property of their own, `etag` by default, which has the `etag` role. 2.0.0-beta8 gave the value as it is, in the header and in the property of the `etag_field`, which keeps it, without the role. `If-Match` still takes the value as it is, unless it ends like a suffix, such as `v1.html.2056`: such a value is sent with its suffix, as the server serves it. A collection with an `etag_field`, whose model has another field named `etag`, is refused: `etag_property` names the property otherwise. See [feature ids and entity tags](usage/collections.md#feature-ids-and-entity-tags).

### Upgrading from 1.x

#### Requirements

- Django 5.2 or newer is required (was 5.0). 5.2, 6.0 and 6.1 are tested.
- The PostgreSQL driver is no longer installed with django-oapif, which used to pull in `psycopg2-binary`. Install one yourself if your project does not already, preferably psycopg 3:

  ```bash
  pip install "psycopg[binary]"
  ```

#### API behaviour

- A `crs`, `bbox-crs` or `Content-Crs` that the collection does not list in its `crs` is now rejected with `400`, instead of being reprojected to. By default a collection lists CRS84 and its storage CRS. Override `OapifCollection.supported_crs()` to [offer more](usage/crs.md#offering-more-crs).
- The spatial extent of a collection is now always given in CRS84, instead of in its storage CRS.
- Feature responses are sent as `application/geo+json` instead of `application/json`, with a `Content-Crs` header. `GET` responses also carry `Vary: Accept`.
- Items follow the model's `Meta.ordering`, with the primary key as tie breaker, so that pages no longer overlap or skip features. A collection that sets `ordering` keeps exactly that ordering.
- Properties come in the order the fields are declared, instead of in an arbitrary order.
- `PUT` and `PATCH` ignore a primary key in the body: they always update the feature in the URL.
- The conformance declaration drops the HTML and OpenAPI 3.0 classes, which the API did not meet, and declares the OpenAPI 3.1 class of Features Part 1 1.1, matching the document actually served.

#### Code that subclasses `OapifCollection`

- `query()` now annotates `_oapif_geometry` with WKB, instead of a GeoJSON dictionary. This only matters if you override `query()` or read that annotation.
- The CRS a collection offers now come from two new hooks, `storage_crs()` and `supported_crs()`.
- `get_queryset()` also gives the extent of a collection, so `/collections` calls it too, for every collection the user may view: one that fails for a user, an anonymous one for instance, now fails their list of collections too, and not only the items of that collection.
- `get_queryset()` also limits the rows a foreign key to its model may reference, so `POST`, `PUT` and `PATCH` call it too, for the collections the key references: one that fails for a user now fails their writes of such a key too, and not only the items of that collection.

### New

- **[Filtering](usage/filtering.md)**: `/items` takes a CQL2 text `filter`, as defined by Features Part 3, and each collection describes the properties it can be filtered on at `/queryables`. QGIS sends the filter of a layer to the server this way, instead of filtering every feature itself. Comparisons, `LIKE`, `BETWEEN`, `IN`, `CASEI` and the spatial functions are supported. This adds pygeofilter to the requirements.
- **GeoArrow**: `/items` and `/items/{featureId}` return an Apache Arrow stream, with GeoArrow WKB geometries, when the request's `Accept` header prefers `application/vnd.apache.arrow.stream`. Paging links come in a `Link` header and the total in `OGC-NumberMatched`. The collection links to this encoding of its items. This needs the new `arrow` extra (`pip install "django-oapif[arrow]"`); without it such requests get a `406`. See [GeoArrow](formats/geoarrow.md).
- **[Curves](fields/geometries.md#curves)**: CircularString, CompoundCurve, CurvePolygon, MultiCurve and MultiSurface columns are served in JSON-FG, the curves in `place`, or in GeoJSON [linearized](fields/geometries.md#linearized-curves) by PostGIS, in the CRS asked for, with the `linearize` parameter and the `linearization_tolerance` of the collection. GeoJSON refuses them otherwise, with a `406` that links both, and so it does the pages of a `GeometryField` column that have a curve. A CircularString of more than 5 arcs, the most JSON-FG allows, is served as a CompoundCurve of its arcs, and accepted back in that form. Writing curves needs GEOS 3.13 and a Django whose GEOS bindings support curves, which no Django release has yet; otherwise writing one returns `501`.
- **[JSON-FG](fields/geometries.md#json-fg)**: the `profile` query parameter, or the `profile` of `application/geo+json` in the `Accept` header, asks for the features of any collection in JSON-FG (`jsonfg`), or in GeoJSON (`rfc7946`), the default. The responses link their profile in a `Link` header, and the pages of items their other pages and their number of features in the headers too, where QGIS reads them in JSON-FG. A collection links its items in JSON-FG, as QGIS 4.2 finds them, and the conformance declaration lists the classes of JSON-FG and the profile query parameter.
- **[JSON-FG input](fields/geometries.md#json-fg-features)**: `POST`, `PUT` and `PATCH` accept a `place`, which is stored instead of the `geometry` fallback, and a `coordRefSys`, which must match the `Content-Crs`. A curve column sent a GeoJSON geometry, such as a linearized curve, answers that the curve goes in `place`.
- **[HTML](formats/html.md)**: browsers get an HTML page of every resource but the API definition, with a map of the features, which the JSON links with the `alternate` relation. `f=html` and `f=json` choose the encoding instead of the `Accept` header. The landing page links Swagger UI with the `service-doc` relation.
- The [`resolve_item_id()`](usage/collections.md#hooks) hook sends the id of an item, as a URL or a [foreign key](fields/foreign-keys.md) referencing it gives it, to the row to read, replace, update, delete or reference. A collection whose rows are replaced, such as versions, can send the id of a replaced row to the row replacing it, as clients like QGIS keep writing to the id they read.
- The [`get_related_queryset()`](usage/collections.md#hooks) hook gives the rows a [foreign key](fields/foreign-keys.md) may take when it references no collection the user may view, such as a key to a model without one: any row of its model by default. Like the queryset of `formfield_for_foreignkey()` in the Django admin, it can keep those of the user, and another key is refused with a `422`.
- A collection can serve its features by another field than the primary key, `id_field`, such as an id that its versions share, and the foreign keys to them by it, and give each feature entity tags made of a field, `etag_field`, one for each representation, such as `"<value>.geojson.crs84"`: in the `ETag` header, and in a read-only property of their own, `etag_property`. A `PUT`, `PATCH` or `DELETE` whose `If-Match` has no tag of the feature, of any representation, is refused with a `412`, a weak tag matching as its strong one, which compression makes of it, and with `if_match_required` one without the header with a `428`. A collection without `etag_field` refuses an `If-Match` other than `*` with a `412`, where it ignored the header. See [feature ids and entity tags](usage/collections.md#feature-ids-and-entity-tags).
- PolyhedralSurface and TIN geometries are served as MultiPolygons, and Triangles as Polygons.
- CRS URIs are accepted with `https://`, and a `Content-Crs` is accepted in angle brackets, the way the responses send it.
- The items `limit` is published under `components/parameters` in the OpenAPI document, which is where QGIS reads the page size from.
- Feature collections carry the `bbox` of the page.
- The schema gives the bounds of a number, from its validators and the range of its column, as its `minimum` and `maximum`. The validators of a string give its `minLength`, `maxLength` and `pattern`. URLs, emails, files, and IP addresses of a single version have their `format`.
- The schema and the queryables give the [choices](fields/index.md#choices) of a field as an inline codelist of Part 5: a `oneOf` with the `const` of each value, titled with its label, in the language of the request. They link the `codelist-inline` profile in a `Link` header, take the `profile` query parameter, which serves that profile whatever it names, and the conformance declaration lists the profiles for codelists class.
- The schema and the queryables describe the items of an `ArrayField` as its base field: their type, their bounds and their [choices](fields/index.md#choices), which ninja leaves out.
- The schema gives the primary key the `id` role, and a [foreign key](fields/foreign-keys.md) the `reference` role, with the collections it references in `x-ogc-collectionId`. The conformance declaration lists the feature references class of Part 5.
- A property that `query()` annotates, from a related model for instance, can be a queryable: `get_queryables()` names it, a filter takes the type of the field its annotation outputs, and the queryables document describes it by that field. See [queryables](usage/filtering.md#queryables).

### Fixes

- Unknown properties in `POST` and `PUT` are always rejected. After a `GET`, they used to be dropped silently.
- Invalid geometries, such as polygons with unclosed rings, and errors raised by validators now return `422`, instead of a server error.
- A write that leaves a feature out of the rows of [`get_queryset()`](usage/collections.md#hooks), such as one moved out of the area of the user, now returns a `201` with its `Location` for a `POST`, and a `204` for a `PUT` or `PATCH`, without the feature. It used to be saved and answered with a server error, which a client could take for a failure and send again, or, with `ATOMIC_REQUESTS`, refused with one.
- A `PUT` or `PATCH` whose [`save_model()`](usage/collections.md#hooks) saves the change on another row, as a collection keeping versions does, answers with that row, which `save_model()` leaves the key of on the item. It answered with the row of the URL, unchanged.
- LineString coordinates are checked against the dimension of the column, like those of the other geometry types.
- Geometry fields declared with `dim=3` accept and serve Z coordinates.
- `POST`, `PUT` and `PATCH` no longer fail with a server error when a foreign key references a model that has no `objects` manager.
- A foreign key to another field than the primary key, with `to_field`, is written as it is served: the value of that field. It was looked up as a primary key, so the value read was refused, or linked the row whose primary key it is.
- An empty point, `POINT EMPTY`, is served as `{"type": "Point", "coordinates": []}`, which RFC 7946 lets readers take for no geometry, instead of failing `/items` and `/items/{featureId}` with a server error. Writes take it too, as they take an empty LineString.
- The schema of a collection is served, and linked from the collection, as `application/schema+json`, as Part 5 requires, instead of `application/json`.
- Decimals are described in the schema as the strings they are served as. They had no type, and QGIS made no field of them.
- Read-only properties are marked `readOnly` in the schema, so QGIS no longer lets them be edited, only to have the write rejected.
- The schema leaves out the fields of `exclude`, which it described although they are neither served nor written.
- The conformance declaration lists the returnables and receivables class of Part 5, which the collections already met by linking their schema.
- The `$id` of a schema is its URI without the query parameters of the request, such as `f=json`.
- The schema gives the position of each property, which QGIS orders the fields of a layer by, instead of alphabetically.
- The members a collection has no value for, such as its `description` or `extent`, are left out instead of being `null`, which OGC API - Features does not allow.
- `/collections` and `/collections/{collectionId}` no longer fail with a server error when the model of a collection has no `objects` manager.
- `/collections` and `/collections/{collectionId}` no longer fail with a server error when the features of a collection stored in a CRS other than EPSG:4326 lie on one horizontal or vertical line, such as two points side by side, as they did in the 2.0 betas.
- The links of the collections of `/collections` keep `collections/` in their path when the request has a query, such as an API key or `f=json`: they answered `404`, and GDAL found no feature. Those of a collection whose id ends in `collections` no longer have it twice.
- A `bbox`, and the geometries of a `filter`, in a CRS other than the storage one, such as CRS84, are reprojected along their edges. Only their corners were, so across Switzerland a box missed features up to 2.6 km inside its edges, and returned others as far outside them.
- A `filter` that is or contains a boolean literal, such as the `filter=TRUE` that QGIS sends when selecting features of a layer whose rule-based renderer has an `ELSE` rule, is accepted. It was refused with a `400`, so selecting by click failed. `INCLUDE` and `EXCLUDE` work as well, which were parsed but refused.
- A `filter` on a property whose name starts with `true` or `false`, such as `true_north`, or is a single letter, such as `x`, is accepted. It was refused with a `400` unless the name was double-quoted.
- The geometries of a `filter` can be tagged with `Z`, as in `POINT Z(7.44 46.95 540)`, which CQL2 allows. They were refused with a `400`.
- A [foreign key](fields/foreign-keys.md) is refused with a `422` when it references a row that its `limit_choices_to` excludes, as the Django admin and `full_clean()` refuse it. Writes ignored it, and took any row the key could otherwise reference.
- An anonymous write no longer needs the CSRF token of Django, which guards the writes of a session: `DjangoAuth` refused it with a `403`, even in a collection that lets anyone write, such as [`AllowAnyCollection`](api.md#django_oapif.AllowAnyCollection).

### Performance

- GeoJSON is serialized directly by pydantic, instead of being validated again by django-ninja and then written with `json.dumps`.
- Geometries are read from the database as WKB, and the bbox of a page is computed from them as they are read.
- Collection extents are computed in the storage CRS, and only their outline is reprojected, instead of every geometry.
- The HTML page of `/collections` no longer computes the extent of every collection, which it does not show: a query each, about 45 ms for a table of 200,000 rows.
- The documentation now has a [deployment](usage/deployment.md) page. Use persistent database connections: PostGIS prepares each reprojection once per connection, which costs about 130 ms, so without them every request in a CRS other than the storage one pays that again.

## 1.x and earlier

The releases before 2.0 are listed on [GitHub](https://github.com/opengisch/django-oapif/releases).
