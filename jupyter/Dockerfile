FROM python:3.12-slim

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1

# Устанавливаем только библиотеки, необходимые для аналитического ноутбука.
COPY requirements.txt /tmp/requirements.txt
RUN pip install --no-cache-dir -r /tmp/requirements.txt

# Jupyter работает от непривилегированного пользователя.
RUN useradd --create-home --uid 1000 jupyter \
    && mkdir -p /home/jupyter/notebooks \
    && chown jupyter:jupyter /home/jupyter/notebooks

USER jupyter
WORKDIR /home/jupyter/notebooks

EXPOSE 8888

CMD ["jupyter", "lab", "--ip=0.0.0.0", "--port=8888", "--no-browser", "--ServerApp.root_dir=/home/jupyter/notebooks"]
