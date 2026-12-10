# How to check the /health endpoint

### Go ahead and run :
```
uvicorn src.mini-shop.main:app --port 8000
```

### Then hit the /health endpoint, either via UI:

```
http://localhost:8000/health
```

### Or via curl :
```
curl http://localhost:8000/health
```