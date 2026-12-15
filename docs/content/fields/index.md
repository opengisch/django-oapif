# Fields

The fields of a model are the properties of its features, except its geometry field, whose value is their
[geometry](geometries.md).

## Properties

Every field is served as a property, the primary key included, in the order the model declares them,
unless the [options](../usage/collections.md#options) of the collection choose others. The primary key, or the [`id_field`](../usage/collections.md#feature-ids-and-entity-tags) of the collection, is also the `id` of the feature, as a string. Reverse relations are not served.

The values are written as JSON:

| Field                                               | Property                                                                   |
|-----------------------------------------------------|----------------------------------------------------------------------------|
| `BooleanField`                                      | boolean                                                                    |
| `IntegerField`, and the other integer fields        | integer                                                                    |
| `FloatField`                                        | number                                                                     |
| `DecimalField`                                      | string: `"1.50"`                                                           |
| `CharField`, `TextField`, and the other text fields | string                                                                     |
| `UUIDField`, `GenericIPAddressField`                | string                                                                     |
| `DateField`                                         | string: `"2026-09-28"`                                                     |
| `DateTimeField`                                     | string, to the millisecond: `"2026-09-28T12:34:56.789Z"`                   |
| `TimeField`                                         | string, to the millisecond: `"12:34:56.789"`                               |
| `DurationField`                                     | string, in ISO 8601: `"P1DT02H00M03S"`                                     |
| `JSONField`                                         | the JSON value                                                             |
| `ArrayField`                                        | array, its items typed, bounded and coded as its base field                |
| `ForeignKey`                                        | the primary key of the referenced row, see [foreign keys](foreign-keys.md) |
| `FileField`, `ImageField`                           | the URL of the file, see [files](files.md)                                 |

Dates, times and durations are written as Django's `DjangoJSONEncoder` writes them.

## Writing properties

A `POST` or a `PUT` takes the properties of a whole feature: those of the fields that have no default and
cannot be null are required. A `PATCH` takes only the properties it changes.

Read-only fields are served, but not written: the fields of files, generated fields, the
[`id_field` and the `etag_field`](../usage/collections.md#feature-ids-and-entity-tags), and those listed in
`readonly_fields`. A write that carries a read-only field, or a property that the collection does not have,
is rejected with a `422 Unprocessable Content`, as is a write with an invalid value. A client that writes
back a feature it has read has to leave out its read-only properties, among them the property of its
[entity tag](../usage/collections.md#feature-ids-and-entity-tags).

The primary key of a `POST` is the one of the feature created, and defaults as the model defines it. A `POST` with
the key of an existing feature is rejected with a `409 Conflict`. `PUT` and `PATCH` ignore the key: they always
change the feature of the URL.

## Schema

`/collections/{collectionId}/schema` returns the [JSON Schema](https://json-schema.org/) of the features of a
collection, as defined by [OGC API - Features - Part 5](https://docs.ogc.org/is/23-058r2/23-058r2.html): the type and
format of each property, its bounds, length, pattern and [choices](#choices), its position, the required and
read-only ones, the primary key or the `id_field`, with the `id` role, and the geometry, with the `primary-geometry`
role and its type as `format`:

```json
{
  "$schema": "https://json-schema.org/draft/2020-12/schema",
  "$id": "https://example.com/oapif/collections/my_app.building/schema",
  "title": "my_app.Building",
  "type": "object",
  "properties": {
    "id": {
      "title": "ID",
      "type": "integer",
      "x-ogc-role": "id",
      "minimum": -9223372036854775808,
      "maximum": 9223372036854775807,
      "x-ogc-propertySeq": 1
    },
    "name": {"title": "Name", "type": "string", "maxLength": 100, "x-ogc-propertySeq": 2},
    "geom": {"title": "geometry", "x-ogc-role": "primary-geometry", "format": "geometry-polygon", "x-ogc-propertySeq": 3}
  },
  "required": ["name"],
  "additionalProperties": false
}
```

A foreign key has the `reference` role, see [foreign keys](foreign-keys.md#schema), and the property of the
[entity tag](../usage/collections.md#feature-ids-and-entity-tags) the `etag` role.

### Choices

The choices of a field are given as an inline codelist, in the `codelist-inline` profile of Part 5: its property
keeps its type, and has a `oneOf` with a schema for each choice, whose `const` is the value, as it is served, and
whose `title` is the label:

```json
"kind": {
  "title": "Kind",
  "type": "string",
  "maxLength": 10,
  "oneOf": [{"const": "house", "title": "House"}, {"const": "shed", "title": "Shed"}],
  "x-ogc-propertySeq": 3
}
```

The choices of the base field of an `ArrayField` are given the same way, in its `items`.

The labels are written in the language Django activates for the request, as the titles of the properties are: with
`LocaleMiddleware`, the one its `Accept-Language` header asks for. The [queryables](../usage/filtering.md#queryables)
give the choices the same way. Both link the profile in a `Link` header,
`<http://www.opengis.net/def/profile/OGC/0/codelist-inline>; rel="profile"`, and the conformance declaration lists
the class of the profiles for codelists. They take the `profile` query parameter that class asks of them, and serve the
inline codelists whatever profile it names, as Part 5 lets a schema with a single profile do: a request for
`codelist-ref` gets them too, and no error.
