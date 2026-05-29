from fastapi import FastAPI, HTTPException
from blockchain_verified import verify_report
from password_storage import set_report_password

app = FastAPI()

@app.post("/api/report/{report_id}/password")
async def update_password(report_id: str, data: dict):
    if set_report_password(report_id, data.get("password", "")):
        return {"message": "Success"}
    raise HTTPException(status_code=500)

@app.get("/api/shared-data/{report_id}")
async def get_data(report_id: str):
    # Logic to check password and return locked: true or the data
    pass
