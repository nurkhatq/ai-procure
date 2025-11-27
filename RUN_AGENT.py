# -*- coding: utf-8 -*-
"""
AI-Procure Agent - Главный файл запуска

ForteBank AI Hackathon 2025 - Task 2
"""
from ai_agent.agent_gemini_sql import GeminiSQLAgent

def main():
    """Главная функция - интерактивный режим"""

    print("="*80)
    print(" "*20 + "AI-PROCURE AGENT v2.0")
    print(" "*10 + "Интеллектуальный анализ госзакупок Казахстана")
    print("="*80)
    print()
    print("Возможности:")
    print("  ✅ Автоматическая генерация SQL через Gemini")
    print("  ✅ Детекция 4 типов мошенничества (72,212 записей)")
    print("  ✅ Проверка черного списка (19,443 поставщика)")
    print("  ✅ ML-анализ аномалий (DBSCAN, Isolation Forest, LOF)")
    print("  ✅ Естественный язык для запросов")
    print()
    print("Примеры запросов:")
    print('  💬 "Найди топ-10 самых дорогих тендеров"')
    print('  💬 "Проверь компанию БИН 230841039849 на мошенничество"')
    print('  💬 "Покажи тендеры с аномальными сроками"')
    print('  💬 "Есть ли завышение цен в медицинских закупках?"')
    print()
    print("Команды:")
    print("  /exit - Выход")
    print("  /help - Справка")
    print()
    print("="*80)

    # Инициализация агента
    try:
        agent = GeminiSQLAgent()
        print("\n✅ Агент инициализирован")
        print("📊 БД подключена: goszakup_fraud_db.sqlite (43 таблицы)")
        print()
    except Exception as e:
        print(f"\n❌ Ошибка инициализации: {e}")
        print("\nПроверьте:")
        print("  1. Файл goszakup_fraud_db.sqlite существует")
        print("  2. Google Gemini API key настроен")
        print("  3. Установлены все зависимости (pip install -r requirements.txt)")
        return

    # Интерактивный цикл
    while True:
        try:
            query = input("\n💬 Ваш запрос: ").strip()

            if not query:
                continue

            # Команды
            if query.lower() == '/exit':
                print("\n👋 До свидания!")
                break

            if query.lower() == '/help':
                print("\n📖 СПРАВКА:")
                print()
                print("Типы запросов:")
                print("  1. Поиск компании: 'Найди компанию БИН 123456789012'")
                print("  2. Проверка на мошенничество: 'Проверь БИН X на мошенничество'")
                print("  3. Топ списки: 'Топ-10 дорогих/дешевых тендеров'")
                print("  4. Аномалии: 'Найди аномалии сроков/цен'")
                print("  5. Фильтры: 'Тендеры на медицину больше 5 млн'")
                print()
                print("Автоматические проверки при анализе компании:")
                print("  ✅ fraud_timeline_anomalies - подозрительные сроки")
                print("  ✅ fraud_price_anomalies - завышение/занижение цен")
                print("  ✅ blacklist - черный список")
                print("  ✅ analysis_clusters - ML аномалии")
                print("  ✅ contracts - статусы договоров")
                print("  ✅ treasury_payments - факт оплаты")
                print()
                continue

            # Обработка запроса
            result = agent.process_query(query)

        except KeyboardInterrupt:
            print("\n\n👋 До свидания!")
            break
        except Exception as e:
            print(f"\n❌ Ошибка: {e}")
            print("Попробуйте переформулировать запрос или введите /help")

if __name__ == "__main__":
    main()
