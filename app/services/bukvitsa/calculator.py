# app/services/bukvitsa/calculator.py

from typing import List, Dict
from .constants import BUKVITSA_MAP, CHAR_REPLACEMENTS


class BukvitsaCalculator:
    @staticmethod
    def parse_name(name: str) -> List[Dict[str, str]]:
        clean_name = name.strip().upper()
        result = []

        for char in clean_name:
            if not char.isalpha():
                continue

            target_char = CHAR_REPLACEMENTS.get(char, char)

            if target_char in BUKVITSA_MAP:
                info = BUKVITSA_MAP[target_char]
                result.append({
                    "letter": target_char,
                    "title": info["name"],
                    "meaning": info["image"]
                })
            else:
                result.append({
                    "letter": target_char,
                    "title": "Исток",
                    "meaning": "Индивидуальный образ проявления духа."
                })

        return result

    @classmethod
    def format_bukvitsa_response(cls, name: str) -> str:
        parsed_letters = cls.parse_name(name)
        if not parsed_letters:
            return "⚠️ Не удалось распознать имя. Введите имя кириллицей."

        lines = [f"📜 <b>Сакральный код имени: {name.capitalize()}</b>\n"]
        for idx, item in enumerate(parsed_letters, 1):
            lines.append(
                f"{idx}. <b>{item['letter']}</b> — <i>{item['title']}</i>\n"
                f"   └ {item['meaning']}"
            )

        lines.append("\n<i>Каждая буква имени задает вектор развития личности и раскрывает глубинные задачи.</i>")
        return "\n".join(lines)
