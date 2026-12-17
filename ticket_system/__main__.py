# -*- coding: utf-8 -*-
"""اجرا:  python -m ticket_system"""
from .cli import run, seed_demo
from .services import BookingService

service = BookingService()
seed_demo(service)
run(service)
