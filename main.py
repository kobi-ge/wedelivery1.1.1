"""
=============================================================================
WEDELIVERY PLATFORM - FASTAPI BACKEND SERVER (main.py)
=============================================================================
This module runs the main Python Web Server for WeDelivery:
- Step-by-Step Role Authentication & Hierarchical Creation.
- Manual Package Creation & Manual Package Editing (PUT /api/packages/{id}).
- Least Privilege Permission Scoping per User Role.
=============================================================================
"""

import os
from typing import Optional, Dict, Any, List
from fastapi import FastAPI, HTTPException, Request, Response, Depends, Header, Query
from fastapi.responses import HTMLResponse, JSONResponse, FileResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from pydantic import BaseModel, Field

import database

# Initialize FastAPI application
app = FastAPI(
    title="WeDelivery Management Platform API",
    description="Backend API for WeDelivery with authentication, data isolation, and manual item editing.",
    version="2.2.0"
)

# Ensure static and templates directories exist
os.makedirs("static/css", exist_ok=True)
os.makedirs("static/js", exist_ok=True)
os.makedirs("templates", exist_ok=True)

# Mount static files
app.mount("/static", StaticFiles(directory="static"), name="static")

# Setup Jinja2 HTML Template engine
templates = Jinja2Templates(directory="templates")


# =============================================================================
# PYDANTIC DATA VALIDATION MODELS
# =============================================================================

class LoginRequest(BaseModel):
    username: str
    password: str
    account_type: Optional[str] = None


class UserCreateRequest(BaseModel):
    username: str = Field(...)
    password: str = Field(...)
    full_name: str = Field(...)
    role: str = Field(...)  # 'secretary', 'driver', 'client'
    email: Optional[str] = ""
    phone: Optional[str] = ""
    vehicle_type: Optional[str] = "van"


class PackageCreateRequest(BaseModel):
    item_name: str = Field(...)
    sender_name: str = Field(...)
    sender_address: str = Field(...)
    recipient_name: str = Field(...)
    recipient_address: str = Field(...)
    recipient_phone: str = Field(...)
    recipient_lat: Optional[float] = None
    recipient_lng: Optional[float] = None
    driver_id: Optional[str] = None
    client_id: Optional[str] = None
    current_status: Optional[str] = "picked_from_store"
    custom_metadata: Optional[Dict[str, Any]] = {}


class PackageUpdateRequest(BaseModel):
    item_name: Optional[str] = None
    sender_name: Optional[str] = None
    sender_address: Optional[str] = None
    recipient_name: Optional[str] = None
    recipient_address: Optional[str] = None
    recipient_phone: Optional[str] = None
    driver_id: Optional[str] = None
    current_status: Optional[str] = None
    notes: Optional[str] = ""


class StatusUpdateRequest(BaseModel):
    new_status: str
    notes: Optional[str] = ""
    location: Optional[str] = ""


class DriverAssignRequest(BaseModel):
    driver_id: Optional[str] = None


class CustomStatusRequest(BaseModel):
    key: str
    label: str
    color: str
    description: Optional[str] = ""


class DriverLocationBeaconRequest(BaseModel):
    latitude: float
    longitude: float
    speed: Optional[float] = 0.0
    heading: Optional[float] = 0.0


# =============================================================================
# STRICT AUTHENTICATION DEPENDENCY
# =============================================================================

def get_current_user(
    authorization: Optional[str] = Header(None),
    token: Optional[str] = Query(None)
) -> Dict[str, Any]:
    """
    STRICT SECURITY MIDDLEWARE:
    Extracts session token from Authorization Header ('Bearer <token>') or query param 'token'.
    Validates token against database. Returns authenticated user object.
    """
    auth_token = None
    if authorization and authorization.startswith("Bearer "):
        auth_token = authorization.split(" ")[1]
    elif token:
        auth_token = token

    if not auth_token:
        raise HTTPException(status_code=401, detail="Authentication required. Please log in with username and password.")

    user = database.verify_token(auth_token)
    if not user:
        raise HTTPException(status_code=401, detail="Invalid or expired session token. Please log in again.")
    
    return user


# =============================================================================
# EVENT LISTENERS
# =============================================================================

@app.on_event("startup")
def startup_event():
    """Triggered when server starts."""
    database.init_db(force_reseed=True)
    print("[SUCCESS] WeDelivery Database initialized successfully with Israeli Hebrew Data!")


# =============================================================================
# PUBLIC WEB & PWA ROUTES
# =============================================================================

@app.get("/", response_class=HTMLResponse)
def read_root(request: Request):
    """Serves the WeDelivery web application UI."""
    return templates.TemplateResponse("index.html", {"request": request})


@app.get("/manifest.json")
def get_pwa_manifest():
    """Serves PWA manifest file."""
    return FileResponse("static/manifest.json", media_type="application/json")


@app.get("/sw.js")
def get_service_worker():
    """Serves PWA Service Worker."""
    return FileResponse("static/sw.js", media_type="application/javascript")


# =============================================================================
# AUTHENTICATION ENDPOINTS
# =============================================================================

@app.post("/api/login")
def api_login(req: LoginRequest):
    """Authenticates user credentials against database hashed passwords."""
    auth_result = database.authenticate_user(req.username, req.password, req.account_type)
    if not auth_result:
        raise HTTPException(
            status_code=401,
            detail=f"Invalid credentials or user account does not match selected account type ('{req.account_type or 'any'}')."
        )
    return auth_result


@app.post("/api/logout")
def api_logout(authorization: Optional[str] = Header(None)):
    """Invalidates active session token."""
    if authorization and authorization.startswith("Bearer "):
        token = authorization.split(" ")[1]
        database.destroy_token(token)
    return {"message": "Logged out successfully"}


@app.get("/api/me")
def api_get_me(current_user: Dict[str, Any] = Depends(get_current_user)):
    """Returns profile for currently authenticated user."""
    return current_user


# =============================================================================
# HIERARCHICAL USER CREATION ENDPOINT
# =============================================================================

@app.post("/api/users")
def api_create_user(
    req: UserCreateRequest,
    current_user: Dict[str, Any] = Depends(get_current_user)
):
    """HIERARCHICAL USER ACCOUNT CREATION."""
    try:
        new_user = database.create_new_user(
            username=req.username,
            password=req.password,
            full_name=req.full_name,
            target_role=req.role,
            email=req.email or "",
            phone=req.phone or "",
            vehicle_type=req.vehicle_type or "van",
            creator_role=current_user["role"]
        )
        return {"message": "User account created successfully", "user": new_user}
    except ValueError as err:
        raise HTTPException(status_code=400, detail=str(err))


@app.get("/api/users")
def api_get_users(
    role: Optional[str] = None,
    current_user: Dict[str, Any] = Depends(get_current_user)
):
    """Retrieves list of users (Restricted to Owner and Secretary)."""
    if current_user["role"] not in ["owner", "secretary"]:
        raise HTTPException(status_code=403, detail="Permission Denied: You are not authorized to view user lists.")
    return database.get_users(role)


# =============================================================================
# SECURED REST API ENDPOINTS WITH LEAST PRIVILEGE DATA ISOLATION
# =============================================================================

@app.get("/health")
def health_check():
    """Kubernetes and OpenShift Liveness/Readiness probe endpoint."""
    return {"status": "ok", "app": "WeDelivery"}


@app.get("/api/statuses")
def api_get_statuses():
    """Returns available fluid statuses (Public endpoint for UI dropdowns & K8s probes)."""
    return database.get_all_statuses()


@app.post("/api/statuses")
def api_create_status(
    req: CustomStatusRequest,
    current_user: Dict[str, Any] = Depends(get_current_user)
):
    """[Owner Only] Dynamically creates a new status tag for the platform."""
    if current_user["role"] != "owner":
        raise HTTPException(status_code=403, detail="Permission Denied: Only the Owner can manage system statuses.")
    
    success = database.add_custom_status(req.key, req.label, req.color, req.description)
    if not success:
        raise HTTPException(status_code=400, detail="Status key already exists or is invalid.")
    
    return {"message": "Status created successfully", "statuses": database.get_all_statuses()}


@app.put("/api/statuses/{key}")
def api_update_status(
    key: str,
    req: CustomStatusRequest,
    current_user: Dict[str, Any] = Depends(get_current_user)
):
    """[Owner Only] Updates existing status display label, color, or description."""
    if current_user["role"] != "owner":
        raise HTTPException(status_code=403, detail="Permission Denied: Only the Owner can modify status configurations.")
    
    updated = database.update_status_config(key, req.label, req.color, req.description)
    if not updated:
        raise HTTPException(status_code=404, detail="Status not found.")
    return {"message": "Status updated successfully", "statuses": database.get_all_statuses()}


@app.delete("/api/statuses/{key}")
def api_delete_status(
    key: str,
    current_user: Dict[str, Any] = Depends(get_current_user)
):
    """[Owner Only] Deletes a custom status."""
    if current_user["role"] != "owner":
        raise HTTPException(status_code=403, detail="Permission Denied: Only the Owner can delete custom statuses.")
    
    deleted = database.delete_custom_status(key)
    if not deleted:
        raise HTTPException(status_code=400, detail="Cannot delete system status or status does not exist.")
    return {"message": "Custom status removed successfully", "statuses": database.get_all_statuses()}


@app.get("/api/drivers")
def api_get_drivers(current_user: Dict[str, Any] = Depends(get_current_user)):
    """Retrieves driver roster."""
    if current_user["role"] not in ["owner", "secretary"]:
        return [{"id": current_user["id"], "full_name": current_user["full_name"]}]
    return database.get_drivers()


@app.get("/api/drivers/{driver_id}/route")
def api_get_driver_route(
    driver_id: str,
    current_user: Dict[str, Any] = Depends(get_current_user)
):
    """Calculates and returns fastest delivery route for driver."""
    if current_user["role"] == "driver" and current_user["id"] != driver_id:
        raise HTTPException(status_code=403, detail="Drivers can only view their own delivery route.")
    elif current_user["role"] == "client":
        raise HTTPException(status_code=403, detail="Clients cannot view driver routes.")

    return database.calculate_optimized_driver_route(driver_id)


@app.post("/api/drivers/{driver_id}/location")
def api_update_driver_gps(
    driver_id: str,
    req: DriverLocationBeaconRequest,
    current_user: Dict[str, Any] = Depends(get_current_user)
):
    """Updates live GPS coordinates from driver mobile app."""
    if current_user["role"] == "driver" and current_user["id"] != driver_id:
        raise HTTPException(status_code=403, detail="Drivers can only report GPS location for their own account.")

    database.update_driver_location(
        driver_id=driver_id,
        lat=req.latitude,
        lng=req.longitude,
        speed=req.speed or 0.0,
        heading=req.heading or 0.0
    )
    return {"message": "Location updated successfully"}


@app.get("/api/packages")
def api_query_packages(
    keyword: Optional[str] = None,
    status: Optional[str] = None,
    driver_id: Optional[str] = None,
    unassigned_only: bool = False,
    current_user: Dict[str, Any] = Depends(get_current_user)
):
    """STRICT LEAST PRIVILEGE DATA ISOLATION ENDPOINT."""
    return database.query_packages(
        user_role=current_user["role"].lower(),
        user_id=current_user["id"],
        keyword=keyword,
        status=status,
        driver_id=driver_id,
        unassigned_only=unassigned_only
    )


@app.get("/api/packages/{package_id}")
def api_get_package_details(
    package_id: str,
    current_user: Dict[str, Any] = Depends(get_current_user)
):
    """Retrieves full details for a single package by UUID or Barcode string."""
    pkg = database.get_package_by_id(package_id)
    if not pkg:
        raise HTTPException(status_code=404, detail="Package not found.")

    if current_user["role"] == "client" and pkg["client_id"] != current_user["id"]:
        raise HTTPException(status_code=403, detail="Permission Denied: You are not authorized to view this package.")
    elif current_user["role"] == "driver" and pkg["driver_id"] and pkg["driver_id"] != current_user["id"]:
        raise HTTPException(status_code=403, detail="Permission Denied: You are not authorized to view this package.")

    return pkg


@app.post("/api/packages")
def api_create_package(
    req: PackageCreateRequest,
    current_user: Dict[str, Any] = Depends(get_current_user)
):
    """[Secretary / Owner] Registers a new package delivery item manually."""
    if current_user["role"].lower() not in ["secretary", "owner"]:
        raise HTTPException(status_code=403, detail="Permission Denied: Only Owner and Secretary can manually add items.")

    new_pkg = database.create_package(req.dict(), created_by_user_id=current_user["id"])
    return {"message": "Package created successfully", "package": new_pkg}


@app.put("/api/packages/{package_id}")
def api_edit_package(
    package_id: str,
    req: PackageUpdateRequest,
    current_user: Dict[str, Any] = Depends(get_current_user)
):
    """
    MANUAL ITEM EDITING ENDPOINT:
    - Owner & Secretary: Can edit all details (Item Name, Sender/Recipient Details, Driver Assignment, Status, Notes).
    - Driver: Can update status/notes for assigned items.
    - Client: Forbidden from editing package details.
    """
    pkg = database.get_package_by_id(package_id)
    if not pkg:
        raise HTTPException(status_code=404, detail="Package not found.")

    role = current_user["role"].lower()

    if role == "client":
        raise HTTPException(status_code=403, detail="Permission Denied: Clients cannot edit package details.")
    elif role == "driver":
        if pkg["driver_id"] and pkg["driver_id"] != current_user["id"]:
            raise HTTPException(status_code=403, detail="Drivers can only update packages assigned to themselves.")
        # Drivers can only update status/notes, not addresses
        update_data = {
            "current_status": req.current_status or pkg["current_status"],
            "notes": req.notes or ""
        }
    else:
        # Owner & Secretary have full editing permissions
        update_data = req.dict(exclude_unset=True)

    updated_pkg = database.update_package_details(
        package_id=package_id,
        update_data=update_data,
        user_id=current_user["id"]
    )
    return {"message": "Package updated successfully", "package": updated_pkg}


@app.put("/api/packages/{package_id}/status")
def api_update_package_status(
    package_id: str,
    req: StatusUpdateRequest,
    current_user: Dict[str, Any] = Depends(get_current_user)
):
    """Updates status for a package."""
    pkg = database.get_package_by_id(package_id)
    if not pkg:
        raise HTTPException(status_code=404, detail="Package not found.")

    if current_user["role"].lower() == "driver":
        if pkg["driver_id"] and pkg["driver_id"] != current_user["id"]:
            raise HTTPException(status_code=403, detail="Drivers can only update status for packages assigned to themselves.")

    updated_pkg = database.update_package_status(
        package_id=package_id,
        new_status=req.new_status,
        user_id=current_user["id"],
        notes=req.notes or "",
        location=req.location or ""
    )
    return {"message": "Status updated successfully", "package": updated_pkg}


@app.put("/api/packages/{package_id}/assign")
def api_assign_driver(
    package_id: str,
    req: DriverAssignRequest,
    current_user: Dict[str, Any] = Depends(get_current_user)
):
    """Assigns a driver to a package."""
    pkg = database.get_package_by_id(package_id)
    if not pkg:
        raise HTTPException(status_code=404, detail="Package not found.")

    if current_user["role"].lower() == "client":
        raise HTTPException(status_code=403, detail="Clients cannot modify driver assignments.")

    updated_pkg = database.assign_driver_to_package(
        package_id=package_id,
        driver_id=req.driver_id,
        user_id=current_user["id"]
    )
    return {"message": "Driver assigned successfully", "package": updated_pkg}


@app.get("/api/packages/{package_id}/audit")
def api_get_package_audit(
    package_id: str,
    current_user: Dict[str, Any] = Depends(get_current_user)
):
    """Returns complete tracking audit trail for a package."""
    pkg = database.get_package_by_id(package_id)
    if not pkg:
        raise HTTPException(status_code=404, detail="Package not found.")

    if current_user["role"] == "client" and pkg["client_id"] != current_user["id"]:
        raise HTTPException(status_code=403, detail="Permission Denied: You are not authorized to view audit logs for this package.")

    return database.get_package_audit_logs(package_id)


@app.get("/api/analytics")
def api_get_analytics(current_user: Dict[str, Any] = Depends(get_current_user)):
    """Returns high-level statistics tailored to user permissions."""
    return database.get_dashboard_analytics(
        user_role=current_user["role"].lower(),
        user_id=current_user["id"]
    )


@app.get("/api/info")
def api_get_info(request: Request):
    """Returns server environment info and local LAN IP for mobile testing."""
    import socket
    local_ip = "127.0.0.1"
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("8.8.8.8", 80))
        local_ip = s.getsockname()[0]
        s.close()
    except Exception:
        pass

    host_header = request.headers.get("host", f"{local_ip}:8000")
    scheme = request.headers.get("x-forwarded-proto", "http")

    return {
        "app_name": "WeDelivery Platform",
        "local_ip": local_ip,
        "port": os.getenv("PORT", "8000"),
        "local_url": f"http://{local_ip}:8000",
        "current_url": f"{scheme}://{host_header}",
        "db_path": database.DB_PATH
    }


if __name__ == "__main__":
    import uvicorn
    import socket
    
    host = os.getenv("HOST", "0.0.0.0")
    port = int(os.getenv("PORT", 8000))

    local_ip = "127.0.0.1"
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("8.8.8.8", 80))
        local_ip = s.getsockname()[0]
        s.close()
    except Exception:
        pass

    print(f"\n=============================================================================")
    print(f"[SUCCESS] WEDELIVERY PLATFORM SERVER RUNNING!")
    print(f"Local Access:   http://localhost:{port}")
    print(f"Mobile Wi-Fi:   http://{local_ip}:{port}")
    print(f"=============================================================================\n")

    uvicorn.run("main:app", host=host, port=port, reload=True)
