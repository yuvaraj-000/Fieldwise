import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import app as fieldwise


class FieldwiseFlows(unittest.TestCase):
    def setUp(self):
        self.tempdir = tempfile.TemporaryDirectory()
        self.original_db = fieldwise.DB_PATH
        self.original_uploads = fieldwise.UPLOAD_DIR
        fieldwise.DB_PATH = Path(self.tempdir.name) / 'test.sqlite'
        fieldwise.UPLOAD_DIR = Path(self.tempdir.name) / 'uploads'
        fieldwise.init_db()
        fieldwise.app.config.update(TESTING=True, WTF_CSRF_ENABLED=False)
        self.client = fieldwise.app.test_client()

    def tearDown(self):
        fieldwise.DB_PATH = self.original_db
        fieldwise.UPLOAD_DIR = self.original_uploads
        self.tempdir.cleanup()

    def sign_up(self):
        return self.client.post('/register', data={'name':'Test Farmer','email':'farmer@example.test','password':'safe-pass-123'}, follow_redirects=True)

    def test_landing_and_language_selection(self):
        self.assertEqual(self.client.get('/').status_code, 200)
        response=self.client.get('/set-language/ta', follow_redirects=True)
        self.assertEqual(response.status_code, 200)
        with self.client.session_transaction() as sess:
            self.assertEqual(sess.get('language'), 'ta')

    def test_account_soil_crop_dashboard_and_pdf(self):
        self.sign_up()
        self.assertEqual(self.client.get('/dashboard').status_code,200)
        soil=self.client.post('/soil',data={'N':'10','P':'42','K':'45','ph':'5.1'},follow_redirects=True)
        self.assertIn(b'Health score',soil.data)
        self.assertIn(b'Low',soil.data)
        crop=self.client.post('/crops',data={'N':'90','P':'42','K':'43','temperature':'20.8','humidity':'82','ph':'6.5','rainfall':'202'},follow_redirects=True)
        self.assertIn(b'Crop recommendations',crop.data)
        report_id=1
        pdf=self.client.get(f'/reports/{report_id}/pdf')
        self.assertEqual(pdf.status_code,200)
        self.assertEqual(pdf.mimetype,'application/pdf')
        self.assertTrue(pdf.data.startswith(b'%PDF'))
        self.assertEqual(self.client.get('/dashboard').status_code,200)

    def test_invalid_soil_values_are_rejected(self):
        self.sign_up()
        response=self.client.post('/soil',data={'N':'-1','P':'30','K':'30','ph':'6'})
        self.assertIn(b'must be between',response.data)

    @patch('app.requests.get')
    def test_weather_report_is_rendered_and_saved(self,mock_get):
        self.sign_up()
        class Response:
            def __init__(self,data): self.data=data
            def json(self): return self.data
        def fake_get(url,**kwargs):
            if 'geocoding' in url:
                return Response({'results':[{'name':'Chennai','country':'India','latitude':13.08,'longitude':80.27}]})
            return Response({'daily':{'time':['2026-12-10'],'temperature_2m_max':[33],'temperature_2m_min':[25],'relative_humidity_2m_mean':[80],'precipitation_sum':[3],'precipitation_probability_max':[40]}})
        mock_get.side_effect=fake_get
        response=self.client.post('/weather',data={'place':'Chennai'},follow_redirects=True)
        self.assertIn(b'Chennai',response.data)
        self.assertIn(b'33',response.data)

    def test_cost_entry_and_chat_fallback(self):
        self.sign_up()
        self.client.post('/costs',data={'date':'2026-12-10','category':'Seeds','amount':'125.50','note':'Season start'})
        dash=self.client.get('/dashboard')
        self.assertIn(b'125.50',dash.data)
        chart=self.client.get('/api/chart-data')
        self.assertEqual(chart.status_code,200)
        self.assertEqual(chart.json[0]['category'],'Seeds')
        self.client.post('/logout',follow_redirects=True)
        signed_in=self.client.post('/login',data={'email':'farmer@example.test','password':'safe-pass-123'},follow_redirects=True)
        self.assertIn(b'Welcome back',signed_in.data)
        answer=self.client.post('/chat',data={'question':'How to check soil?','language':'ta'},follow_redirects=True)
        self.assertIn('மண்'.encode(),answer.data)

    def test_bundled_leaf_model_returns_class_and_confidence(self):
        try:
            import tensorflow  # noqa: F401
        except ImportError:
            self.skipTest('TensorFlow is optional in the slim Python 3.14 environment')
        self.sign_up()
        from PIL import Image
        image=Image.new('RGB',(224,224),(75,130,55)); stream=io.BytesIO(); image.save(stream,'JPEG'); stream.seek(0)
        response=self.client.post('/disease',data={'leaf':(stream,'leaf.jpg')},content_type='multipart/form-data',follow_redirects=True)
        self.assertIn(b'PREDICTED CLASS',response.data)
        self.assertIn(b'Confidence',response.data)
        self.assertNotIn(b'MobileNetV2 model is not installed yet',response.data)

    def test_leaf_upload_explains_model_setup_when_model_absent(self):
        self.sign_up()
        from PIL import Image
        image=Image.new('RGB',(32,32),(75,130,55)); stream=io.BytesIO(); image.save(stream,'JPEG'); stream.seek(0)
        with patch.object(fieldwise.ROOT,'__truediv__',wraps=fieldwise.ROOT.__truediv__) if False else unittest.mock.patch('pathlib.Path.exists',return_value=False):
            response=self.client.post('/disease',data={'leaf':(stream,'leaf.jpg')},content_type='multipart/form-data',follow_redirects=True)
        self.assertIn(b'Photo received',response.data)
        self.assertIn(b'MobileNetV2',response.data)


if __name__=='__main__':
    unittest.main(verbosity=2)
