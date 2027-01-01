# How to check the /health endpoint
 
### Run:
```
uvicorn src.mini_shop.main:app --port 8000
```
You are set up (almost) !
### Then hit the /health endpoint, either via UI:
 
```
http://localhost:8000/health
```
 
### Or via curl :
```
curl http://localhost:8000/health
```
### For the Dockerfile , first build the image, then run: 
```
docker build -t mini_shop .
docker run -p 8000:8000 mini_shop
```
 
### Or, chmod + x the run.sh file and run it:
```
chmod +x run.sh
./run.sh
```
 
 
 
 
 
 
 
 