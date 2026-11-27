from datetime import datetime, timedelta, timezone
from sqlalchemy import select
from .db import SessionLocal
from .models import Camera, DetectionEvent, EventStatus, Site, Tenant

# Run migrations first: alembic upgrade head
# Idempotently adds test stream configuration to existing seeded cameras.
def seed():
    with SessionLocal() as db:
        tenant = db.scalar(select(Tenant).where(Tenant.name == "Demo Warehouse"))
        if tenant is None:
            tenant = Tenant(name="Demo Warehouse")
            db.add(tenant)
            db.flush()
        site = db.scalar(select(Site).where(Site.tenant_id == tenant.id, Site.name == "Warehouse A"))
        if site is None:
            site = Site(tenant_id=tenant.id, name="Warehouse A", location_label="Demo facility")
            db.add(site)
            db.flush()
        cams=[]
        for name,path in [("Entrance Camera","demo-entrance"),("Loading Bay Camera","demo-loading")]:
            cam = db.scalar(select(Camera).where(Camera.site_id == site.id,Camera.name == name))
            if cam is None:
                cam=Camera(tenant_id=tenant.id,site_id=site.id,name=name,enabled=True)
                db.add(cam)
                db.flush()
            cam.source_type="test_stream"
            cam.state="configured"
            cam.media_path=path
            cams.append(cam)
        if not db.scalar(select(DetectionEvent.id).where(DetectionEvent.tenant_id==tenant.id).limit(1)):
            dummy=[(0,"person_detected",.94,EventStatus.pending),(1,"restricted_zone_entry",.87,EventStatus.pending),(0,"person_detected",.76,EventStatus.false_positive),(1,"person_detected",.91,EventStatus.authorized),(0,"restricted_zone_entry",.89,EventStatus.confirmed)]
            now=datetime.now(timezone.utc)
            for i,(index,kind,conf,status) in enumerate(dummy):
                db.add(DetectionEvent(tenant_id=tenant.id,camera_id=cams[index].id,event_type=kind,confidence=conf,status=status,model_identifier="simulator-v1",note="Synthetic data, not AI",created_at=now-timedelta(minutes=i*7)))
        db.commit()
        print("God's Eye demo tenant, 2 camera stream slots, and detection samples ready.")

if __name__ == "__main__": seed()
