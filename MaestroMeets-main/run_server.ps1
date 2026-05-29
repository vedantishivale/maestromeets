# Run MedInsight AI Server
Set-Location "D:\PVG 2.0\healthcare n edutech\server"
& "C:\Users\jagdi\AppData\Local\Programs\Python\Python313\python.exe" -m uvicorn main:app --reload --host 0.0.0.0 --port 8000
