## Run
pip install -r requirements.txt -r requirements-ml.txt -r requirements-ui.txt

Terminal 1: `uvicorn app.main:app --reload`
Terminal 2: `streamlit run frontend/app.py`