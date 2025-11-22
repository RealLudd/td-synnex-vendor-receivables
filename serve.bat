@echo off
pushd "%~dp0"
echo Starting local server at http://localhost:8000
py -m http.server 8000
popd
