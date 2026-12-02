from aiogram.fsm.state import State, StatesGroup


class RegStates(StatesGroup):
    waiting_gender = State()
    waiting_first_name = State()
    waiting_last_name = State()
    waiting_dob = State()


class NotifyStates(StatesGroup):
    waiting_custom_time = State()


class CompatibilityStates(StatesGroup):
    waiting_partner_dob = State()


class NatalChartStates(StatesGroup):
    waiting_birth_time = State()
    waiting_birth_city = State()


class PromoStates(StatesGroup):
    waiting_promo_code = State()


class AdminPromoStates(StatesGroup):
    waiting_code = State()
    waiting_tier = State()
    waiting_days = State()
    waiting_max_uses = State()


class AdminBroadcastStates(StatesGroup):
    waiting_broadcast_message = State()
    waiting_broadcast_confirm = State()


class AdminResetUserStates(StatesGroup):
    waiting_target_user_id = State()


class DreamStates(StatesGroup):
    waiting_dream_text = State()


class BukvitsaStates(StatesGroup):
    waiting_name = State()


class OracleStates(StatesGroup):
    waiting_for_question = State()


class TarotTimeStates(StatesGroup):
    waiting_custom_time = State()


class TimezoneStates(StatesGroup):
    waiting_custom_tz = State()
