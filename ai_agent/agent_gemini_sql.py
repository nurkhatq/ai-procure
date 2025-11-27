# -*- coding: utf-8 -*-
"""
AI-Procure Agent с Gemini-генерацией SQL запросов
Архитектура: User Query → Gemini генерирует SQL → Выполняем → Gemini анализирует
"""
import sys
import io
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')

import os
import sqlite3
import pandas as pd
import google.generativeai as genai
from typing import List, Dict, Any
import json

# Настройка Gemini
GEMINI_API_KEY = "AIzaSyA2O-R8UaXjgtsFdjEbKFlAM8MnjYZeD8A"
genai.configure(api_key=GEMINI_API_KEY)

class GeminiSQLAgent:
    """AI агент с Gemini-генерацией SQL запросов"""

    def __init__(self):
        self.model = genai.GenerativeModel('gemini-pro-latest')

        # Подключаемся к БД (используем только goszakup_fraud_db.sqlite - там всё)
        self.conn_main = sqlite3.connect('goszakup_fraud_db.sqlite')

        # Получаем схему БД
        self.db_schema = self._get_database_schema()

    def _get_database_schema(self) -> str:
        """Получаем полную схему обеих баз данных"""

        schema = """
# ВАЖНО: ИСПОЛЬЗУЕТСЯ ТОЛЬКО ОДНА БД - goszakup_fraud_db.sqlite
# ВСЕ ТАБЛИЦЫ В ОДНОЙ БД! НЕ используй префиксы main. или fraud. - просто имя таблицы!

# КРИТИЧЕСКАЯ ПРОБЛЕМА С БИН/ИИН:
# БИН хранится как REAL (число с плавающей точкой), что приводит к ПОТЕРЕ ТОЧНОСТИ!
# Пример: 230841039849 хранится как 2.308410e+11 и теряет последние цифры!
# РЕШЕНИЕ: Используй CAST или printf для правильного отображения:
# ПРАВИЛЬНО: printf('%012.0f', s.bin) as bin_str
# НЕПРАВИЛЬНО: просто s.bin (будет научная нотация)

# СХЕМА БАЗЫ ДАННЫХ goszakup_fraud_db.sqlite

## lots (100,000 строк) - Основная таблица лотов/тендеров
ВАЖНО: Реальные колонки (НЕ используй несуществующие!):
- id: Уникальный ID лота (INTEGER)
- lot_number: Номер лота (TEXT)
- ref_lot_status_id: ID статуса лота (INTEGER)
- trd_buy_number_anno: Номер объявления о закупке (TEXT)
- trd_buy_id: ID закупки (INTEGER)
- name_ru: Название тендера на русском (TEXT) - ИСПОЛЬЗУЙ ДЛЯ ПОИСКА!
- name_kz: Название тендера на казахском (TEXT)
- description_ru: Описание на русском (TEXT)
- description_kz: Описание на казахском (TEXT)
- amount: Сумма тендера в тенге (REAL) - ИСПОЛЬЗУЙ ДЛЯ ФИЛЬТРАЦИИ!
- count: Количество (REAL)
- customer_id: ID заказчика (INTEGER)
- customer_bin: БИН заказчика (INTEGER)
- customer_name_ru: Название заказчика (TEXT)
- customer_name_kz: Название заказчика на казахском (TEXT)
- last_update_date: Дата последнего обновления (TEXT)
- ref_trade_methods_id: ID метода закупки (INTEGER)
- dumping: Демпинг (INTEGER, 0/1)
- psd_sign: Признак ПСД (INTEGER, 0/1)
- consulting_services: Консалтинговые услуги (INTEGER, 0/1)
- is_light_industry: Легкая промышленность (INTEGER, 0/1)
- is_construction_work: Строительные работы (INTEGER, 0/1)
- index_date: Дата индексации (TEXT) - ПОСЛЕДНЯЯ ДАТА ОБНОВЛЕНИЯ
- system_id: ID системы (INTEGER)

НЕТ КОЛОНОК: start_date, end_date, delivery_place, category_code!

## suppliers - Поставщики
КРИТИЧЕСКИ ВАЖНО: БИН/ИИН может быть в ТРЕХ полях!
- pid: ID поставщика (INTEGER) - ОСНОВНОЙ КЛЮЧ!
- bin: БИН поставщика (REAL) - ПОИСК ПО БИН ЗДЕСЬ! ⚠️ ПОТЕРЯ ТОЧНОСТИ!
- iin: ИИН поставщика (REAL) - ПОИСК ПО ИИН ЗДЕСЬ! ⚠️ ПОТЕРЯ ТОЧНОСТИ!
- inn: ИНН поставщика (REAL)
- unp: УНП поставщика (REAL)
- parent_subject: Родительская организация БИН (REAL) - ТОЖЕ МОЖЕТ СОДЕРЖАТЬ БИН! ⚠️ ПОТЕРЯ ТОЧНОСТИ!

⚠️ ВАЖНО: bin, iin, parent_subject хранятся как REAL, что вызывает ПОТЕРЮ ТОЧНОСТИ!
Для правильного отображения используй printf:
SELECT printf('%012.0f', s.bin) as bin_str, printf('%012.0f', s.parent_subject) as parent_bin
- name_ru: Краткое название на русском (TEXT)
- name_kz: Краткое название на казахском (TEXT)
- full_name_ru: Полное название на русском (TEXT)
- full_name_kz: Полное название на казахском (TEXT)
- email: Email (TEXT)
- phone: Телефон (TEXT)
- website: Сайт (TEXT)
- regdate: Дата регистрации (TEXT)
- country_code: INTEGER - JOIN с ref_countries.code!
- qvazi: Квазигосударственный (INTEGER, 0/1)
- customer: Заказчик (INTEGER, 0/1)
- supplier: Поставщик (INTEGER, 0/1)
- organizer: Организатор (INTEGER, 0/1)
- is_single_org: Единственная организация (INTEGER, 0/1)
- mark_resident: Резидент (INTEGER, 0/1)
- index_date: Дата индексации (TEXT)

ВАЖНО: Для поиска компании по БИН используй:
WHERE bin = X OR iin = X OR parent_subject = X

НЕТ КОЛОНОК: supplier_id (используй pid!), supplier_biin (используй bin!), supplier_name_ru (используй name_ru!)

## contracts - Договоры
ВАЖНО: Реальные колонки:
- id: ID договора (INTEGER) - ОСНОВНОЙ КЛЮЧ!
- contract_number: Номер договора (TEXT)
- contract_number_sys: Системный номер (TEXT)
- trd_buy_id: ID закупки (INTEGER) - СВЯЗЬ С lots.trd_buy_id!
- trd_buy_number_anno: Номер объявления (TEXT)
- ref_contract_type_id: INTEGER - JOIN с ref_contract_type.id для названия типа!
- ref_contract_status_id: INTEGER - JOIN с ref_contract_status.id для названия статуса!
- crdate: Дата создания (TEXT)
- contract_sum: Сумма договора (REAL)
- contract_sum_wnds: Сумма с НДС (REAL)
- supplier_id: ID поставщика (INTEGER) - СВЯЗЬ С suppliers.pid!
- supplier_biin: БИН поставщика (REAL) - можно использовать для поиска
- customer_id: ID заказчика (INTEGER)
- customer_bin: БИН заказчика (INTEGER)
- index_date: Дата индексации (TEXT)

РЕКОМЕНДАЦИЯ: Для полного анализа делай JOIN с ref_contract_status и ref_contract_type!

НЕТ КОЛОНОК: lot_id (используй trd_buy_id!), sign_date (используй crdate!), ec_end_date, contract_status (используй ref_contract_status_id!), customer_name_ru

---

# СХЕМА БАЗЫ ДАННЫХ goszakup_fraud_db.sqlite

## lots (100,000 строк) - Дубликат основных лотов
- Структура аналогична goszakup_data.db.lots

## treasury_payments (таблица в fraud_db) - Казначейские платежи (21,000 строк)
ВАЖНО: Реальные колонки:
- id: ID платежа (INTEGER)
- nom_za: Номер заявки (TEXT)
- contract_id: ID договора (INTEGER)
- dt_reg: Дата регистрации (TEXT)
- nom_uved: Номер уведомления (INTEGER)
- supplier: Название поставщика (TEXT)
- rnn_supplier: РНН поставщика (INTEGER)
- code_supplier: Код поставщика (INTEGER)
- nom_dog: Номер договора (TEXT)
- dt_dog: Дата договора (TEXT)
- pay_description: Описание платежа (TEXT) - ВАЖНО!
- item_description: Описание статьи (TEXT)
- pay_amount: Сумма платежа (REAL) - ВАЖНО!
- pay_date: Дата платежа (TEXT) - ВАЖНО!
- unit_price: Цена за единицу (REAL)
- quantity: Количество (INTEGER)
- type_bujet: Тип бюджета (INTEGER)
- budget_name_ru: Название бюджета (TEXT)
- budget_name_kz: Название бюджета на казахском (TEXT)
- accounting_date: Дата бухучета (INTEGER)
- index_date: Дата индексации (TEXT)

НЕТ КОЛОНОК: pay_doc_num (используй nom_za!), customer_id, customer_name_ru, customer_biin (нет в этой таблице!)

## blacklist (19,443 строк) - Черный список недобросовестных поставщиков
ВАЖНО: Реальные колонки:
- id: ID записи (INTEGER)
- pid: ID поставщика (INTEGER)
- supplier_biin: БИН поставщика (REAL)
- supplier_innunp: ИНН/УНП поставщика (REAL)
- supplier_name_ru: Название на русском (TEXT)
- supplier_name_kz: Название на казахском (TEXT)
- kato_list: Список КАТО (TEXT)
- system_id: ID системы (INTEGER)

НЕТ КОЛОНОК: reason, add_date (эти данные отсутствуют в БД!)

## analysis_clusters (2,000 строк) - ML кластеризация аномалий
- lot_id: ID лота
- buy_id: ID закупки
- amount: Сумма
- kmeans_4: Кластер K-Means (4 кластера)
- kmeans_6: Кластер K-Means (6 кластеров)
- kmeans_8: Кластер K-Means (8 кластеров)
- dbscan_label: Метка DBSCAN (-1 = аномалия)
- isolation_score: Оценка Isolation Forest (0 = аномалия, 1 = норма)
- lof_score: Оценка Local Outlier Factor (0 = аномалия, 1 = норма)

## graph_nodes (3,657 строк) - Узлы графа поставщиков
- supplier_id: ID поставщика
- degree: Степень узла (количество связей)
- pagerank: PageRank оценка важности поставщика

## graph_edges (7,363 строк) - Ребра графа (связи между поставщиками)
- supplier1: ID первого поставщика
- supplier2: ID второго поставщика
- weight: Вес связи (количество совместных тендеров)

## СПРАВОЧНИКИ (ОБЯЗАТЕЛЬНО используй для JOIN!):

### ref_trade_methods - Методы закупок
- code: Код метода (INTEGER) - СВЯЗЬ с lots.ref_trade_methods_id
- name_ru: Название на русском (TEXT)
- name_kz: Название на казахском (TEXT)
- symbol_code: Символьный код (TEXT)
Пример JOIN:
SELECT l.*, rtm.name_ru as trade_method_name FROM lots l
LEFT JOIN ref_trade_methods rtm ON l.ref_trade_methods_id = rtm.code

### ref_buy_status - Статусы закупок
- id: ID статуса (INTEGER)
- code: Код (TEXT)
- name_ru: Название на русском (TEXT)
- name_kz: Название на казахском (TEXT)

### ref_contract_status - Статусы договоров (ВАЖНО!)
- id: ID статуса (INTEGER) - СВЯЗЬ с contracts.ref_contract_status_id
- code: Код (TEXT)
- name_ru: Название на русском (TEXT) - "Действует", "Расторгнут" и т.д.
- name_kz: Название на казахском (TEXT)
Пример JOIN:
SELECT c.*, rcs.name_ru as status_name FROM contracts c
LEFT JOIN ref_contract_status rcs ON c.ref_contract_status_id = rcs.id

### ref_contract_type - Типы договоров
- id: ID типа (INTEGER) - СВЯЗЬ с contracts.ref_contract_type_id
- code: Код (TEXT)
- name_ru: Название на русском (TEXT)
- name_kz: Название на казахском (TEXT)

### ref_kato - Регионы (КАТО)
- code: Код региона (INTEGER)
- name_ru: Название на русском (TEXT)
- name_kz: Название на казахском (TEXT)
- level_: Уровень (INTEGER)
- full_name_ru: Полное название (TEXT)

### ref_countries - Страны
- code: Код страны (INTEGER) - СВЯЗЬ с suppliers.country_code
- name_ru: Название на русском (TEXT)
- name_kz: Название на казахском (TEXT)
- code_2: 2-буквенный код (TEXT)
- code_3: 3-буквенный код (TEXT)
Пример JOIN:
SELECT s.*, rc.name_ru as country_name FROM suppliers s
LEFT JOIN ref_countries rc ON s.country_code = rc.code

## ТАБЛИЦЫ ДЕТЕКЦИИ МОШЕННИЧЕСТВА (FRAUD DETECTION):

### fraud_timeline_anomalies (24,530 записей) - Аномалии сроков тендеров
НАЗНАЧЕНИЕ: Выявляет подозрительно короткие или долгие сроки проведения тендеров и исполнения контрактов
- id: ID записи (INTEGER)
- contract_id: ID договора (INTEGER)
- contract_number: Номер договора (TEXT)
- supplier_biin: БИН поставщика (REAL)
- supplier_name: Название поставщика (TEXT)
- announce_date: Дата объявления тендера (TEXT)
- contract_date: Дата подписания договора (TEXT)
- finish_date: Дата завершения (TEXT)
- tender_duration_days: Срок тендера в днях (INTEGER) - от объявления до подписания
- execution_duration_days: Срок исполнения в днях (INTEGER) - от подписания до завершения
- category: Категория закупки (TEXT) - Строительство, Оборудование, Услуги, Медицина, Продукты, Прочее
- avg_tender_duration: Средний срок тендера в этой категории (REAL)
- avg_execution_duration: Средний срок исполнения в этой категории (REAL)
- tender_deviation_pct: Отклонение срока тендера от нормы в % (REAL) - например: -80 (на 80% быстрее), +150 (в 2.5 раза дольше)
- execution_deviation_pct: Отклонение срока исполнения от нормы в % (REAL)
- is_tender_anomaly: 1=аномальный срок тендера (отклонение >50%), 0=норма (INTEGER)
- is_execution_anomaly: 1=аномальный срок исполнения (отклонение >50%), 0=норма (INTEGER)
- is_critical: 1=КРИТИЧЕСКАЯ АНОМАЛИЯ (оба срока аномальные!), 0=нет (INTEGER)
- contract_sum: Сумма контракта (REAL)

ПРИМЕНЕНИЕ: Слишком короткие сроки тендера могут указывать на коррупцию (заранее договорились)
Пример запроса:
SELECT * FROM fraud_timeline_anomalies WHERE is_critical = 1 ORDER BY contract_sum DESC LIMIT 10

### fraud_cartel_groups (0 записей) - Картельные группы
НАЗНАЧЕНИЕ: Выявляет группы компаний (3+), которые систематически встречаются в одних лотах (5+ раз)
- id: ID записи (INTEGER)
- cartel_hash: Хэш группы для идентификации (TEXT)
- cartel_size: Размер картеля (количество компаний) (INTEGER)
- supplier_biin: БИН участника картеля (REAL)
- supplier_name: Название участника (TEXT)
- total_lots_together: Сколько раз встречались вместе (INTEGER)
- total_lots_won: Сколько лотов выиграл этот участник (INTEGER)
- win_rate_pct: Процент побед (REAL)
- other_cartel_members: Другие участники картеля через запятую (TEXT)
- total_sum_won: Общая сумма выигранных контрактов (REAL)
- avg_contract_sum: Средняя сумма контракта (REAL)
- is_active_cartel: 1=встречались в последние 6 месяцев, 0=неактивный (INTEGER)
- suspicion_level: 1=низкий (5-7 встреч), 2=средний (7-10), 3=высокий (10+) (INTEGER)

ПРИМЕЧАНИЕ: В текущих данных таблица пуста (1 поставщик на лот), но структура готова для реальных данных

### fraud_cannon_fodder (0 записей) - Пушечное мясо
НАЗНАЧЕНИЕ: Выявляет компании, которые систематически участвуют в тендерах, но почти всегда проигрывают одной и той же компании
- id: ID записи (INTEGER)
- victim_biin: БИН жертвы (пушечное мясо) (REAL)
- victim_name: Название жертвы (TEXT)
- winner_biin: БИН победителя (кто всегда выигрывает) (REAL)
- winner_name: Название победителя (TEXT)
- total_meetings: Сколько раз встречались в одних лотах (INTEGER)
- victim_wins: Сколько раз жертва выиграла (INTEGER)
- winner_wins: Сколько раз победитель выиграл (INTEGER)
- victim_win_rate_pct: Процент побед жертвы (REAL)
- winner_win_rate_pct: Процент побед победителя (REAL) - >70% для включения
- total_sum_lost: Общая сумма проигранных контрактов (REAL)
- avg_contract_sum: Средняя сумма контракта (REAL)
- is_systematic: 1=систематическое (10+ встреч), 0=нет (INTEGER)
- is_active: 1=встречались в последние 6 месяцев, 0=нет (INTEGER)
- confidence_score: Уверенность 0-100% (чем выше, тем вероятнее схема) (REAL)

ПРИМЕНЕНИЕ: Компании-пушечное мясо создают видимость конкуренции, но реально не конкурируют
ПРИМЕЧАНИЕ: В текущих данных таблица пуста (1 поставщик на лот), но структура готова

### fraud_price_anomalies (47,682 записи) - Аномалии цен
НАЗНАЧЕНИЕ: Выявляет контракты с ценами, отличающимися от рыночных более чем на ±10%
- id: ID записи (INTEGER)
- contract_id: ID договора (INTEGER)
- contract_number: Номер договора (TEXT)
- lot_id: ID лота (INTEGER)
- supplier_biin: БИН поставщика (REAL)
- supplier_name: Название поставщика (TEXT)
- contract_sum: Сумма контракта (REAL)
- market_price: Рыночная цена (медиана по категории) (REAL)
- category: Категория закупки (TEXT)
- price_deviation_pct: Отклонение от рынка в % (REAL) - например: -25 (дешевле на 25%), +80 (дороже на 80%)
- is_anomaly: 1=аномалия (отклонение >±10%), 0=норма (INTEGER)
- anomaly_type: "OVERPRICED" (завышена) или "UNDERPRICED" (занижена) (TEXT)
- risk_level: 1=низкий (10-20%), 2=средний (20-50%), 3=высокий (>50%) (INTEGER)
- contract_date: Дата контракта (TEXT)

ПРИМЕНЕНИЕ: OVERPRICED указывает на завышение цен (откат), UNDERPRICED - на демпинг или фиктивные закупки
Пример запроса:
SELECT * FROM fraud_price_anomalies WHERE anomaly_type = 'OVERPRICED' AND risk_level = 3 ORDER BY price_deviation_pct DESC LIMIT 20

ВАЖНО: При анализе компании ВСЕГДА проверяй эти таблицы для выявления мошеннических схем!

### ref_units - Единицы измерения
- code: Код (INTEGER)
- name_ru: Название на русском (TEXT)
- name_kz: Название на казахском (TEXT)
- alpha_code: Буквенный код (TEXT)

### ref_budget_type - Типы бюджета
- id: ID (INTEGER)
- code: Код (INTEGER)
- name_ru: Название на русском (TEXT)
- name_kz: Название на казахском (TEXT)

### ref_finsource - Источники финансирования
- id: ID (INTEGER)
- code: Код (INTEGER)
- name_ru: Название на русском (TEXT)
- name_kz: Название на казахском (TEXT)
- nogz: НГЗ (TEXT)

ВАЖНО: Для лучшего анализа ВСЕГДА делай LEFT JOIN со справочниками!
Это даст Gemini больше контекста для анализа.

---

# ВАЖНЫЕ СВЯЗИ:
- lots.customer_id → заказчики
- lots.trd_buy_id → contracts.trd_buy_id (связь лот-договор)
- suppliers.pid → contracts.supplier_id (поставщик в договоре)
- contracts.id → fraud_timeline_anomalies.contract_id (проверка аномалий сроков)
- contracts.id → fraud_price_anomalies.contract_id (проверка завышения цен)
- suppliers.bin/iin/parent_subject → fraud_timeline_anomalies.supplier_biin (аномалии по БИН)
- suppliers.bin/iin/parent_subject → fraud_price_anomalies.supplier_biin (ценовые аномалии)
- lots.id → analysis_clusters.lot_id (ML аномалии)
- suppliers.pid → graph_nodes.supplier_id (граф связей)
- suppliers.bin → blacklist.supplier_biin (черный список)

# ВАЖНЫЕ ЗАМЕЧАНИЯ:

## 1. ТЕКУЩАЯ ДАТА: 2025-11-27
⚠️ ВАЖНО: Данные в БД относятся к ноябрю 2025 года!
Даты в формате 2025-11-XX это ТЕКУЩИЕ даты, а НЕ будущие!
НЕ говори что это "будущие даты" или "ошибка данных" - это корректные актуальные данные!

## 2. Структура БД
- Используется ОДНА база данных: goszakup_fraud_db.sqlite
- Содержит 43+ таблицы включая lots (100K), suppliers (50K+), contracts (80K+)
- Все таблицы в ОДНОЙ БД - НЕ используй префиксы main. или fraud.!

## 3. ДЕТЕКЦИЯ МОШЕННИЧЕСТВА (4 специальные таблицы):

### fraud_timeline_anomalies (24,530 записей)
- Автоматическая детекция аномалий СРОКОВ тендеров и исполнения
- is_critical=1: КРИТИЧЕСКАЯ аномалия (оба срока аномальные)
- is_tender_anomaly=1: подозрительный срок тендера (>50% отклонение)
- is_execution_anomaly=1: подозрительный срок исполнения (>50% отклонение)
- tender_deviation_pct: отклонение в % (например -100 = мгновенный тендер 0 дней)
- СХЕМЫ: Мгновенные тендеры (0 дней), мгновенное исполнение (0 дней), затянутые процессы

### fraud_price_anomalies (47,682 записи)
- Автоматическая детекция ЗАВЫШЕНИЯ/ЗАНИЖЕНИЯ цен (>±10% от рынка)
- anomaly_type='OVERPRICED': завышение (откаты, коррупция)
- anomaly_type='UNDERPRICED': занижение (демпинг, фиктивные закупки)
- risk_level=3: высокий риск (>50% отклонение)
- risk_level=2: средний риск (20-50%)
- risk_level=1: низкий риск (10-20%)
- price_deviation_pct: отклонение в % (например +1000 = в 10 раз дороже рынка)

### fraud_cartel_groups (0 записей - структура готова)
- Детекция картельных сговоров (3+ компании в 5+ лотах вместе)
- Пока пусто: в текущих данных 1 поставщик на лот

### fraud_cannon_fodder (0 записей - структура готова)
- Детекция "пушечного мяса" (компании всегда проигрывают одному победителю)
- Пока пусто: в текущих данных 1 поставщик на лот

## 4. ML АНОМАЛИИ (analysis_clusters):
- dbscan_label = -1: аномалия по DBSCAN
- isolation_score = 0: аномалия по Isolation Forest
- lof_score = 0: аномалия по LOF

## 5. ДРУГИЕ ПРОВЕРКИ:
- blacklist (19,443 записей): недобросовестные поставщики
- graph_nodes/edges: связи между поставщиками (PageRank, degree)
- treasury_payments (21,000 записей): казначейские платежи

## 6. ПРИ АНАЛИЗЕ КОМПАНИИ ОБЯЗАТЕЛЬНО ПРОВЕРЯЙ:
✅ fraud_timeline_anomalies - подозрительные сроки
✅ fraud_price_anomalies - завышение/занижение цен
✅ blacklist - в черном списке?
✅ analysis_clusters - ML аномалии
✅ contracts + ref_contract_status - статус договоров
✅ treasury_payments - факт оплаты
"""
        return schema

    def generate_sql(self, user_query: str) -> Dict[str, Any]:
        """
        Генерируем SQL запрос через Gemini

        Returns:
            {
                'queries': [
                    {
                        'database': 'main' или 'fraud',
                        'sql': 'SELECT ...',
                        'description': 'Что ищем'
                    }
                ],
                'reasoning': 'Почему эти запросы'
            }
        """

        prompt = f"""
Ты - эксперт по SQL и анализу данных госзакупок Казахстана.

СХЕМА БАЗЫ ДАННЫХ:
{self.db_schema}

ЗАПРОС ПОЛЬЗОВАТЕЛЯ:
"{user_query}"

ТВОЯ ЗАДАЧА:
1. Проанализировать запрос пользователя
2. Определить, какие таблицы и из какой БД нужны
3. Сгенерировать SQL запросы для получения данных

ПРАВИЛА:
- Используй ONLY SQLite синтаксис
- ВАЖНО: ВСЕ таблицы в ОДНОЙ БД! НЕ используй префиксы main. или fraud. - только имя таблицы!
- database: ВСЕГДА указывай "main" (не "fraud"!)
- ОБЯЗАТЕЛЬНО используй LIMIT для больших выборок (макс 50 строк)
- Для поиска по тексту используй LIKE '%слово%'
- Для поиска компании по БИН/ИИН используй: WHERE bin = X OR iin = X OR parent_subject = X
- Для лучшего контекста ВСЕГДА делай LEFT JOIN со справочниками (ref_contract_status, ref_countries и т.д.)
- ПРИ АНАЛИЗЕ КОМПАНИИ обязательно проверяй fraud_timeline_anomalies и fraud_price_anomalies!
- Для поиска ML аномалий используй analysis_clusters
- Для проверки поставщиков используй blacklist
- Суммы в тенге (1 млн = 1,000,000)
- ТЕКУЩАЯ ДАТА: 2025-11-27 (даты 2025-11-XX это АКТУАЛЬНЫЕ данные, НЕ будущие!)

ПРИМЕРЫ ХОРОШИХ ЗАПРОСОВ:

1. Поиск компании по БИН с ПРАВИЛЬНЫМ отображением (ИДЕАЛЬНО):
SELECT s.pid, s.name_ru,
       printf('%012.0f', s.bin) as bin_str,
       printf('%012.0f', s.iin) as iin_str,
       printf('%012.0f', s.parent_subject) as parent_bin_str
FROM suppliers
WHERE s.bin = 123456789012 OR s.iin = 123456789012 OR s.parent_subject = 123456789012

2. Договоры с названиями статусов (ПРАВИЛЬНО):
SELECT c.*, rcs.name_ru as status_name
FROM contracts c
LEFT JOIN ref_contract_status rcs ON c.ref_contract_status_id = rcs.id
WHERE c.supplier_biin = 123456789012

3. Поставщики с названиями стран и ПРАВИЛЬНЫМ БИН (ИДЕАЛЬНО):
SELECT s.name_ru,
       printf('%012.0f', s.bin) as bin_str,
       rc.name_ru as country_name
FROM suppliers s
LEFT JOIN ref_countries rc ON s.country_code = rc.code
WHERE s.pid = 12345

⚠️ ВАЖНО: ВСЕГДА используй printf('%012.0f', s.bin) для отображения БИН/ИИН!
Иначе получишь научную нотацию (2.308410e+11) вместо полного номера!

ВЕРНИ JSON В ТАКОМ ФОРМАТЕ:
{{
    "reasoning": "Объяснение, почему выбраны эти запросы",
    "queries": [
        {{
            "database": "main",
            "sql": "SELECT id, name_ru, amount FROM lots WHERE name_ru LIKE '%школ%' AND amount > 10000000 ORDER BY amount DESC LIMIT 20",
            "description": "Тендеры на строительство школ больше 10 млн"
        }}
    ]
}}

ОТВЕТ (только JSON, без комментариев):
"""

        try:
            response = self.model.generate_content(prompt)
            result_text = response.text.strip()

            # Извлекаем JSON из ответа
            if '```json' in result_text:
                result_text = result_text.split('```json')[1].split('```')[0].strip()
            elif '```' in result_text:
                result_text = result_text.split('```')[1].split('```')[0].strip()

            result = json.loads(result_text)
            return result

        except Exception as e:
            print(f"❌ Ошибка генерации SQL: {e}")
            return {
                'reasoning': f"Ошибка: {e}",
                'queries': []
            }

    def execute_queries(self, queries: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """Выполняем SQL запросы"""

        results = []

        for i, query_info in enumerate(queries):
            db_name = query_info['database']
            sql = query_info['sql']
            desc = query_info.get('description', 'Запрос')

            print(f"\n{'='*80}")
            print(f"ЗАПРОС #{i+1}: {desc}")
            print(f"База: {db_name}")
            print(f"SQL: {sql}")
            print('='*80)

            try:
                # Выполняем запрос (используем одну main БД)
                df = pd.read_sql_query(sql, self.conn_main)

                print(f"\n✅ Найдено строк: {len(df)}")

                if len(df) > 0:
                    print(f"\nПРИМЕР ДАННЫХ (первые 3 строки):")
                    print(df.head(3).to_string(index=False))

                    results.append({
                        'query_num': i+1,
                        'description': desc,
                        'database': db_name,
                        'sql': sql,
                        'data': df,
                        'rows': len(df),
                        'success': True
                    })
                else:
                    print("\n⚠️ Данные не найдены")
                    results.append({
                        'query_num': i+1,
                        'description': desc,
                        'database': db_name,
                        'sql': sql,
                        'data': None,
                        'rows': 0,
                        'success': True
                    })

            except Exception as e:
                print(f"\n❌ ОШИБКА: {e}")
                results.append({
                    'query_num': i+1,
                    'description': desc,
                    'database': db_name,
                    'sql': sql,
                    'error': str(e),
                    'success': False
                })

        return results

    def analyze_results(self, user_query: str, query_results: List[Dict[str, Any]]) -> str:
        """Gemini анализирует результаты SQL запросов"""

        # Формируем контекст для Gemini
        context = f"""
ИСХОДНЫЙ ЗАПРОС ПОЛЬЗОВАТЕЛЯ:
"{user_query}"

РЕЗУЛЬТАТЫ SQL ЗАПРОСОВ:

"""

        for result in query_results:
            context += f"\n{'='*80}\n"
            context += f"ЗАПРОС #{result['query_num']}: {result['description']}\n"
            context += f"База: {result['database']}\n"

            if result['success']:
                if result.get('data') is not None and len(result['data']) > 0:
                    df = result['data']
                    context += f"Найдено строк: {len(df)}\n\n"
                    context += "ДАННЫЕ:\n"
                    context += df.to_string(index=False, max_rows=30)
                    context += "\n"
                else:
                    context += "Данные не найдены\n"
            else:
                context += f"ОШИБКА: {result.get('error')}\n"

        # Отправляем Gemini для анализа
        prompt = f"""
Ты - эксперт-аналитик госзакупок Казахстана.

{context}

ТВОЯ ЗАДАЧА:
1. Проанализировать полученные данные
2. Ответить на исходный запрос пользователя конкретно и детально
3. Использовать КОНКРЕТНЫЕ ЦИФРЫ, ID, названия из данных
4. Выявить аномалии, риски, подозрительные паттерны если есть
5. Дать рекомендации если нужно

КРИТИЧЕСКИ ВАЖНО - ДЛИНА ОТВЕТА:
⚠️ СТАРАЙСЯ ДАВАТЬ КОРОТКИЕ И КОНКРЕТНЫЕ ОТВЕТЫ!
- Если можно ответить в 3-5 предложениях - делай это!
- Длинные ответы ТОЛЬКО если данных много или запрос сложный
- НЕ пиши длинные введения и заключения
- Сразу к делу: цифры, факты, конкретика
- Пример ХОРОШЕГО короткого ответа:
  "Найдено 5 договоров на сумму 12.3 млн тенге. Все в статусе 'Действует'.
   Аномалий не обнаружено. Компания не в черном списке."
- Пример ПЛОХОГО длинного ответа:
  "Уважаемый пользователь! Я тщательно проанализировал... [много текста]...
   В результате детального исследования... [еще текст]... Выводы: ..."

ВАЖНО:
- Используй конкретные ID, номера тендеров, суммы из данных
- Если нашлись аномалии (fraud_timeline_anomalies, fraud_price_anomalies, blacklist) - опиши их
- Если данных нет - так и скажи кратко
- Отвечай на русском языке
- Будь конкретен и структурирован
- ТЕКУЩАЯ ДАТА: 2025-11-27 (даты 2025-11-XX это актуальные данные, НЕ будущие!)

ОТВЕТ:
"""

        try:
            response = self.model.generate_content(prompt)
            return response.text
        except Exception as e:
            return f"❌ Ошибка анализа: {e}"

    def process_query(self, user_query: str) -> str:
        """Главный метод: обработка запроса пользователя"""

        print(f"\n{'#'*80}")
        print(f"ЗАПРОС ПОЛЬЗОВАТЕЛЯ: {user_query}")
        print('#'*80)

        # Шаг 1: Gemini генерирует SQL
        print("\n[ШАГ 1] Генерация SQL запросов через Gemini...")
        sql_plan = self.generate_sql(user_query)

        print(f"\n💡 REASONING: {sql_plan['reasoning']}")
        print(f"\n📊 Сгенерировано запросов: {len(sql_plan['queries'])}")

        if not sql_plan['queries']:
            return "❌ Не удалось сгенерировать SQL запросы"

        # Шаг 2: Выполняем SQL запросы
        print("\n[ШАГ 2] Выполнение SQL запросов...")
        results = self.execute_queries(sql_plan['queries'])

        # Шаг 3: Gemini анализирует результаты
        print("\n[ШАГ 3] Анализ результатов через Gemini...")
        analysis = self.analyze_results(user_query, results)

        print("\n" + "="*80)
        print("ФИНАЛЬНЫЙ ОТВЕТ:")
        print("="*80)
        print(analysis)
        print("="*80)

        return analysis

    def interactive(self):
        """Интерактивный режим"""

        print("\n" + "="*80)
        print("🤖 AI-PROCURE AGENT (Gemini SQL Generation)")
        print("="*80)
        print("Архитектура: User Query → Gemini генерирует SQL → Выполняем → Gemini анализирует")
        print("\nКоманды:")
        print("  /exit - Выход")
        print("  /test - Запустить тесты")
        print("="*80)

        while True:
            try:
                user_input = input("\n💬 Ваш вопрос: ").strip()

                if not user_input:
                    continue

                if user_input.lower() == '/exit':
                    print("👋 До свидания!")
                    break

                if user_input.lower() == '/test':
                    self.run_tests()
                    continue

                # Обрабатываем запрос
                self.process_query(user_input)

            except KeyboardInterrupt:
                print("\n\n👋 До свидания!")
                break
            except Exception as e:
                print(f"\n❌ Ошибка: {e}")

    def run_tests(self):
        """Тестовые запросы"""

        tests = [
            "Найди тендеры на строительство школ больше 10 миллионов тенге",
            "Покажи топ-5 самых дорогих тендеров на медицинское оборудование",
            "Есть ли аномалии в тендерах на ремонт дорог?",
            "Какие поставщики в черном списке?",
            "Найди тендеры заказчика 'Акимат' с подозрительными платежами"
        ]

        for i, test in enumerate(tests, 1):
            print(f"\n{'#'*80}")
            print(f"ТЕСТ #{i}")
            print('#'*80)

            self.process_query(test)

            if i < len(tests):
                input("\n⏸️  Нажмите Enter для следующего теста...")

    def __del__(self):
        """Закрываем соединения"""
        try:
            self.conn_main.close()
        except:
            pass


if __name__ == "__main__":
    agent = GeminiSQLAgent()
    agent.interactive()
