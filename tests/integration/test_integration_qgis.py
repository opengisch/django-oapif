import json
from urllib.parse import urlencode
from urllib.request import urlopen

from osgeo import gdal
from qgis.core import (
    Qgis,
    QgsDataSourceUri,
    QgsEditError,
    QgsExpression,
    QgsExpressionContext,
    QgsExpressionContextUtils,
    QgsFeature,
    QgsFeatureRequest,
    QgsNetworkAccessManager,
    QgsPoint,
    QgsProject,
    QgsRectangle,
    QgsVectorDataProvider,
    QgsVectorLayer,
    QgsWkbTypes,
    edit,
)
from qgis.PyQt.QtCore import QCoreApplication
from qgis.testing import start_app, unittest

start_app()

# GDAL reads the curves of JSON-FG since its 3.12
GDAL_READS_CURVES = int(gdal.VersionInfo()) >= 3120000

ROOT_URL = "http://django:8000/oapif/"
COLLECTIONS_URL = "http://django:8000/oapif/collections"
POINTS_URL = "http://django:8000/oapif/collections/tests.point_2056_10fields"


def get_json(url, **params):
    """The JSON of a GET, which raises on an error status: qgis-slim has no requests."""
    with urlopen(f"{url}?{urlencode(params)}" if params else url) as response:
        return json.load(response)


class TestStack(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.project = QgsProject.instance()
        cls.user = "admin"
        cls.password = "123"

    def test_endpoint_ok(self):
        for url in (ROOT_URL, COLLECTIONS_URL, POINTS_URL):
            with urlopen(url) as response:
                self.assertEqual(response.status, 200)

    def test_collection_exists(self):
        res = get_json(COLLECTIONS_URL)
        self.assertTrue("tests.point_2056_10fields" in [collection["id"] for collection in res["collections"]])

    def test_many_points(self):
        points = get_json(POINTS_URL)
        self.assertTrue(len(points) > 1)

    def test_load_layer(self):
        uri = QgsDataSourceUri()
        uri.setParam("service", "wfs")
        uri.setParam("typename", "tests.point_2056_10fields")
        uri.setParam("url", ROOT_URL)
        layer = QgsVectorLayer(uri.uri(), "point", "OAPIF")
        self.assertTrue(layer.isValid())

        layer = self.project.addMapLayer(layer)
        self.assertIsNotNone(layer)

        for f in layer.getFeatures("field_str_0 is not null"):
            self.assertIsInstance(f, QgsFeature)

        self.assertFalse(bool(layer.dataProvider().capabilities() & QgsVectorDataProvider.Capability.AddFeatures))

    def test_load_and_edit_with_basic_auth(self):
        uri = QgsDataSourceUri()
        uri.setParam("service", "wfs")
        uri.setParam("typename", "tests.point_2056_10fields")
        uri.setParam("url", ROOT_URL)
        uri.setUsername("admin")
        uri.setPassword("123")

        layer = QgsVectorLayer(uri.uri(), "point", "OAPIF")
        self.assertTrue(layer.isValid())
        layer = self.project.addMapLayer(layer)
        self.assertIsNotNone(layer)

        self.assertTrue(bool(layer.dataProvider().capabilities() & QgsVectorDataProvider.Capability.AddFeatures))

        f = next(layer.getFeatures())
        self.assertIsInstance(f, QgsFeature)

        # f["field_str_0"] = "xyz"
        # with edit(layer):
        #    layer.updateFeature(f)

        # f = next(layer.getFeatures("field_str_0='xyz'"))
        # self.assertIsInstance(f, QgsFeature)

        # create with geometry
        f = QgsFeature()
        f.setFields(layer.fields())
        f["field_bool"] = True
        f["field_str_0"] = "Super Green"
        geom = QgsPoint(2345678.0, 1234567.0)
        f.setGeometry(geom.clone())
        with edit(layer):
            layer.addFeature(f)
        f = next(layer.getFeatures("field_str_0='Super Green'"))
        self.assertIsInstance(f, QgsFeature)
        self.assertEqual(geom.asWkt(), f.geometry().asWkt())

    def test_load_and_edit_with_missing_field(self):
        uri = QgsDataSourceUri()
        uri.setParam("service", "wfs")
        uri.setParam("typename", "tests.mandatoryfield")
        uri.setParam("url", ROOT_URL)
        uri.setUsername("admin")
        uri.setPassword("123")

        layer = QgsVectorLayer(uri.uri(), "point", "OAPIF")
        self.assertTrue(layer.isValid())
        layer = self.project.addMapLayer(layer)
        self.assertIsNotNone(layer)

        self.assertTrue(bool(layer.dataProvider().capabilities() & QgsVectorDataProvider.Capability.AddFeatures))

        f = QgsFeature()
        f.setFields(layer.fields())
        f.setGeometry(QgsPoint(2345678.0, 1234567.0))
        f["text_mandatory_field"] = None

        with self.assertRaises(QgsEditError) as ctx, edit(layer):
            layer.addFeature(f)

        # the version of pydantic in the URL of its error changes
        error_message = str(ctx.exception)
        self.assertIn("ERROR: 1 feature(s) not added.", error_message)
        self.assertIn("tests.mandatoryfield/items - server replied: Unprocessable Entity", error_message)
        self.assertIn('"type": "string_type"', error_message)
        self.assertIn('"text_mandatory_field"', error_message)
        self.assertRegex(error_message, r"https://errors\.pydantic\.dev/\d+\.\d+/v/string_type")

        f = next(layer.getFeatures())
        self.assertIsInstance(f, QgsFeature)

    def test_load_layer_with_point_type(self):
        uri = QgsDataSourceUri()
        uri.setParam("service", "wfs")
        uri.setParam("typename", "tests.point_2056_10fields")
        uri.setParam("url", ROOT_URL)
        layer = QgsVectorLayer(uri.uri(), "point", "OAPIF")
        self.assertTrue(layer.isValid())
        layer = self.project.addMapLayer(layer)
        self.assertIsNotNone(layer)
        self.assertEqual(layer.geometryType(), QgsWkbTypes.PointGeometry)

    def test_load_layer_with_linestring_type(self):
        uri = QgsDataSourceUri()
        uri.setParam("service", "wfs")
        uri.setParam("typename", "tests.line_2056_10fields")
        uri.setParam("url", ROOT_URL)
        layer = QgsVectorLayer(uri.uri(), "line", "OAPIF")
        self.assertTrue(layer.isValid())
        layer = self.project.addMapLayer(layer)
        self.assertIsNotNone(layer)
        self.assertEqual(layer.geometryType(), QgsWkbTypes.LineGeometry)

    def test_load_layer_with_multipolygon_type(self):
        uri = QgsDataSourceUri()
        uri.setParam("service", "wfs")
        uri.setParam("typename", "tests.polygon_2056")
        uri.setParam("url", ROOT_URL)
        layer = QgsVectorLayer(uri.uri(), "polygon", "OAPIF")
        self.assertTrue(layer.isValid())
        layer = self.project.addMapLayer(layer)
        self.assertIsNotNone(layer)
        self.assertEqual(layer.geometryType(), QgsWkbTypes.PolygonGeometry)

    def test_load_empty_layer_with_point_type(self):
        uri = QgsDataSourceUri()
        uri.setParam("service", "wfs")
        uri.setParam("typename", "tests.point_2056_empty")
        uri.setParam("url", ROOT_URL)
        layer = QgsVectorLayer(uri.uri(), "point", "OAPIF")
        self.assertTrue(layer.isValid())
        layer = self.project.addMapLayer(layer)
        self.assertIsNotNone(layer)
        self.assertEqual(layer.featureCount(), 0)
        self.assertEqual(layer.geometryType(), QgsWkbTypes.PointGeometry)

    def test_layer_filters_are_applied_by_the_server(self):
        # with the filtering classes of Part 3, QGIS sends the filter of a layer to the server instead of
        # filtering every feature itself: the features it gets back have to be the ones it would have picked
        requested = []

        def record(reply):
            requested.append(reply.request().url().toString())

        # the main thread instance relays the replies of every thread, unlike the requests about to be created
        manager = QgsNetworkAccessManager.instance()
        manager.finished.connect(record)
        self.addCleanup(manager.finished.disconnect, record)

        uri = QgsDataSourceUri()
        uri.setParam("service", "wfs")
        uri.setParam("typename", "tests.point_2056_10fields")
        uri.setParam("url", ROOT_URL)
        for expression in (
            '"field_int" >= 500',
            """"field_int" >= 500 AND "field_str_0" LIKE 'a%'""",
            """"field_str_0" ILIKE 'A%'""",
            'NOT ("field_int" < 500)',
            '"field_int" IN (1, 2, 3) OR "field_int" BETWEEN 100 AND 110',
            '"field_str_1" IS NULL',
            # in the CRS of the layer, which QGIS sends as the filter-crs
            (
                "intersects_bbox($geometry, geom_from_wkt('POLYGON((2508500 1152000, 2510000 1152000, "
                "2510000 1153500, 2508500 1153500, 2508500 1152000))'))"
            ),
        ):
            with self.subTest(expression=expression):
                layer = QgsVectorLayer(uri.uri(), "point", "OAPIF")
                self.assertTrue(layer.isValid())
                picked = QgsExpression(expression)
                context = QgsExpressionContext(QgsExpressionContextUtils.globalProjectLayerScopes(layer))
                expected = set()
                for feature in layer.getFeatures():
                    context.setFeature(feature)
                    if picked.evaluate(context):
                        expected.add(feature["id"])

                requested.clear()
                self.assertTrue(layer.setSubsetString(expression))
                filtered = {feature["id"] for feature in layer.getFeatures()}
                QCoreApplication.processEvents()

                self.assertEqual(filtered, expected)
                self.assertTrue(any("filter=" in url for url in requested), requested)

    def test_selecting_with_a_constant_filter(self):
        # the select tool adds the filter of the renderer to its request, which is TRUE for a rule-based renderer
        # with an ELSE rule, and QGIS sends it as filter=TRUE
        requested = []

        def record(reply):
            requested.append(reply.request().url().toString())

        manager = QgsNetworkAccessManager.instance()
        manager.finished.connect(record)
        self.addCleanup(manager.finished.disconnect, record)

        uri = QgsDataSourceUri()
        uri.setParam("service", "wfs")
        uri.setParam("typename", "tests.point_2056_10fields")
        uri.setParam("url", ROOT_URL)
        # in the CRS of the layer
        rect = QgsRectangle(2508500, 1152000, 2510000, 1153500)
        # each from a layer of its own, as a layer keeps the features it downloaded
        layer = QgsVectorLayer(uri.uri(), "point", "OAPIF")
        self.assertTrue(layer.isValid())
        expected = {feature["id"] for feature in layer.getFeatures(QgsFeatureRequest().setFilterRect(rect))}
        layer = QgsVectorLayer(uri.uri(), "point", "OAPIF")
        self.assertTrue(layer.isValid())

        requested.clear()
        request = QgsFeatureRequest().setFilterRect(rect).setFilterExpression("TRUE")
        selected = {feature["id"] for feature in layer.getFeatures(request)}
        QCoreApplication.processEvents()

        self.assertTrue(expected)
        self.assertEqual(selected, expected)
        self.assertTrue(any("filter=TRUE" in url for url in requested), requested)

    def curve_layer(self, url: str = ROOT_URL, **params) -> QgsVectorLayer:
        uri = QgsDataSourceUri()
        uri.setParam("service", "wfs")
        uri.setParam("typename", "tests.curvepolygon_2056")
        uri.setParam("url", url)
        for name, value in params.items():
            uri.setParam(name, value)
        return QgsVectorLayer(uri.uri(), "curves", "OAPIF")

    def test_curves_are_refused_in_geojson(self):
        # QGIS fails to load the layer, rather than giving it features without geometry
        self.assertFalse(self.curve_layer().isValid())

    def test_curves_are_linearized_on_request(self):
        # QGIS asks for it with the query of the URL of the connection, which it adds to every request
        layer = self.curve_layer(f"{ROOT_URL}?linearize=true")

        self.assertTrue(layer.isValid())
        self.assertEqual(layer.crs().authid(), "EPSG:2056")
        feature = next(layer.getFeatures())
        # the points GeoJSON has, in the storage CRS
        served = get_json(
            f"{COLLECTIONS_URL}/tests.curvepolygon_2056/items/{feature['id']}",
            crs="http://www.opengis.net/def/crs/EPSG/0/2056",
            linearize="true",
        )
        ring = feature.geometry().constGet().exteriorRing()
        self.assertEqual([[point.x(), point.y()] for point in ring.points()], served["geometry"]["coordinates"][0])
        # the rounded corner, linearized
        self.assertGreater(ring.numPoints(), 7)

    @unittest.skipUnless(Qgis.QGIS_VERSION_INT >= 40200, "QGIS tells JSON-FG from GeoJSON by the link since 4.2")
    def test_jsonfg_is_read_through_its_link(self):
        # in pages QGIS reads from the headers
        uri = QgsDataSourceUri()
        uri.setParam("service", "wfs")
        uri.setParam("typename", "tests.point_2056_10fields")
        uri.setParam("url", ROOT_URL)
        uri.setParam("outputformat", "application/fg+json")
        uri.setParam("pageSize", "100")
        layer = QgsVectorLayer(uri.uri(), "point", "OAPIF")
        self.assertTrue(layer.isValid())

        features = list(layer.getFeatures())
        self.assertEqual(len(features), get_json(f"{POINTS_URL}/items")["numberMatched"])
        self.assertEqual(layer.crs().authid(), "EPSG:2056")
        # in "place", in the storage CRS
        point = features[0].geometry().asPoint()
        self.assertGreaterEqual(point.x(), 2508500)
        self.assertGreaterEqual(point.y(), 1152000)

    @unittest.skipUnless(
        Qgis.QGIS_VERSION_INT >= 40200 and GDAL_READS_CURVES, "needs QGIS 4.2, and GDAL 3.12 for the curves of JSON-FG"
    )
    def test_curves_are_read_in_jsonfg(self):
        layer = self.curve_layer(outputformat="application/fg+json")

        self.assertTrue(layer.isValid())
        self.assertEqual(layer.wkbType(), QgsWkbTypes.CurvePolygon)
        # held, as constGet points into the geometry, which a temporary would free
        geometry = next(layer.getFeatures()).geometry()
        self.assertTrue(geometry.constGet().hasCurvedSegments())
