FROM python:3.14-slim

RUN python -m pip install --no-cache-dir "pytest>=8.4,<10"
COPY run_pytest.py /runner/run_pytest.py

ENV PYTEST_DISABLE_PLUGIN_AUTOLOAD=1
USER 65532:65532
ENTRYPOINT ["python", "-I", "-B", "/runner/run_pytest.py"]
