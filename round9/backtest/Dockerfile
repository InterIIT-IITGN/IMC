# Analysis image (imc-r8-sim): the backtest image + pandas and pytest. Build after `backtest.py build`:
#   docker build -t imc-r8-sim -f round9/backtest/Dockerfile round9/backtest
FROM imc-r8-backtest
USER root
RUN pip install --no-cache-dir pandas==2.2.3 pytest
