# -*- coding: utf-8 -*-
"""
states/registration.py — V3.1
Совместимость с ТЗ: отдельный модуль для FSM натальной карты.
Реэкспорт из app.states
"""
from app.states import NatalChartStates, RegStates, CompatibilityStates, NotifyStates

__all__ = ["NatalChartStates", "RegStates", "CompatibilityStates", "NotifyStates"]
