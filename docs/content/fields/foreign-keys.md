# Foreign keys

A foreign key is served as the primary key of the row it references.

Given two models:

```python
class Parent(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4)
    geom = models.PointField(srid=4326)


class Child(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4)
    geom = models.PointField(srid=4326)
    parent = models.ForeignKey(Parent, on_delete=models.CASCADE)
```

```python
oapif.register_collection(Parent)
oapif.register_collection(Child)
```

A feature of the `Child` collection looks like this:

```json
{
  "type": "Feature",
  "id": "8a4b3a52-5b0e-4bd4-9c8f-0c5b1f6f3f2e",
  "geometry": {
    "type": "Point",
    "coordinates": [0.0, 0.0]
  },
  "properties": {
    "id": "8a4b3a52-5b0e-4bd4-9c8f-0c5b1f6f3f2e",
    "parent": "2310f561-39a4-4393-844c-19c99a12f45d"
  }
}
```

Writes take the same primary key, in `POST`, `PUT` and `PATCH`. A key that references no row is rejected with a
`422 Unprocessable Content`:

```json
{
  "detail": [
    {
      "loc": ["body", "feature", "properties", "parent"],
      "msg": "Foreign key not found",
      "type": "value_error"
    }
  ]
}
```

So is a key with the [`reference` role](#schema) to a row that the collections it references do not serve the user:
a user cannot link a feature to one that [`get_queryset()`](../usage/collections.md#hooks) hides from them, such as
someone else's, nor tell it from a row that does not exist. A key that a `PUT` or a `PATCH` writes back unchanged is
kept, though, even if its row is no longer served. A key without the role may reference any row of its model, or
those [`get_related_queryset()`](../usage/collections.md#hooks) keeps, such as the rows of the user, as the
queryset of `formfield_for_foreignkey()` does in the Django admin. Either way, the row has to meet the
`limit_choices_to` of the key, as the admin and `full_clean()` require.

A key with the role is the id of a feature, which the collections it references resolve with
[`resolve_item_id()`](../usage/collections.md#hooks), as they do the id of a URL.

A key to a model whose collections serve their features by an
[`id_field`](../usage/collections.md#feature-ids-and-entity-tags) is served as that field of the row it references,
read with the features in a single query, and its schema has the type of that field. A key to a row that is gone, which
the database does not check with `db_constraint=False`, is served null. Writes take that value, which the
collections it references resolve and look up by their `id_field`, and [filters](../usage/filtering.md) compare the key
with it. The collections of a model must then agree on their `id_field`. When none of them is served to the user,
[`get_related_queryset()`](../usage/collections.md#hooks) has to keep a single row of each id, as `get_queryset()` does,
such as the current versions: the key would take any of them otherwise.

The reverse relations, the children of a parent here, are not served.

## Schema

The [schema](index.md#schema) of the collection gives the property the `reference` role of
[Part 5](https://docs.ogc.org/is/23-058r2/23-058r2.html), with the collections of the referenced model that the user may
view in `x-ogc-collectionId`: a single id, or a list when the model has several collections.

```json
"parent": {
  "title": "Parent",
  "type": "string",
  "format": "uuid",
  "x-ogc-role": "reference",
  "x-ogc-collectionId": "my_app.parent",
  "x-ogc-propertySeq": 2
}
```

A key to a model without a collection, or to another field than its primary key, has no role.
