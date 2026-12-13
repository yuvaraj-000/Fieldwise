"""Start original Fieldwise on a trusted local network for Android testing."""
import os
import runpy
from flask import Flask

if __name__ == '__main__':
    if not os.environ.get('FLASK_SECRET_KEY'):
        raise SystemExit('Set FLASK_SECRET_KEY to a private random value before starting.')
    original_run = Flask.run
    def lan_run(self, *args, **kwargs):
        kwargs.update(host='0.0.0.0', port=5000, debug=False, use_reloader=False)
        return original_run(self, *args, **kwargs)
    Flask.run = lan_run
    runpy.run_module('app', run_name='__main__')
