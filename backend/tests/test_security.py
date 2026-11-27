import pytest
from fastapi import HTTPException
from app.camera_connect import approved_ip, approved_path

@pytest.mark.parametrize('ip', ['127.0.0.1','152.12.1.2','169.254.1.2','localhost','8.8.8.8'])
def test_rejects_non_lan_addresses(ip):
    with pytest.raises(HTTPException): approved_ip(ip)

@pytest.mark.parametrize('ip', ['192.168.1.42','172.16.20.5','10.0.0.5'])
def test_accepts_private_lan_addresses(ip, monkeypatch):
    from app.config import settings
    monkeypatch.setattr(settings, 'camera_allowed_cidrs', '192.168.1.0/24,172.16.20.0/24,10.0.0.0/24')
    assert approved_ip(ip)==ip

def test_rtsp_path_validation():
    assert approved_path('/cam/realmonitor?channel=1&subtype=0')=='cam/realmonitor?channel=1&subtype=0'
    for bad in ['','rtsp://evil.example/x','something#fragment','user@host/path']:
        with pytest.raises(HTTPException): approved_path(bad)
