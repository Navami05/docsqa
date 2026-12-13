## Run
pip install -r requirements.txt -r requirements-ml.txt -r requirements-ui.txt

Terminal 1: `uvicorn app.main:app --reload`
Terminal 2: `streamlit run frontend/app.py`

Corpus: FastAPI docs (MIT license), commit `a11076c7e22a1d756f3641e7e4a8d8b4b886b229`.