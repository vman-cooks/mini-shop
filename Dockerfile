#Start with python 3.13 slim (Debian based) image
FROM python:3.13-slim
#Get uv from the public docker registry and copy it to the image
COPY --from=ghcr.io/astral-sh/uv:latest /uv /uvx /bin/
#Set working directory to /app
WORKDIR /app
#Install dependencies from pyproject.toml and uv.lock
COPY pyproject.toml uv.lock README.md ./
#Copy the source code to the image
COPY src ./src
#Install dependencies with uv
RUN uv sync
#Start the app at boot , port 8000 is exposed to the host machine
EXPOSE 8000
CMD ["uv", "run", "uvicorn", "src.mini_shop.main:app", "--host", "0.0.0.0", "--port", "8000"]






