# -*- coding: utf-8 -*-
"""
Создание таблиц для детекции мошеннических схем в госзакупках

4 таблицы:
1. fraud_timeline_anomalies - Аномалии сроков (слишком короткие/долгие)
2. fraud_cartel_groups - Картельные группы (3+ компании в 5+ лотах)
3. fraud_cannon_fodder - Пушечное мясо (проигрывают одной компании)
4. fraud_price_anomalies - Аномалии цен (отклонение от рыночной цены)
"""

import sys
import io
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')

import sqlite3
import pandas as pd
import numpy as np
from datetime import datetime, timedelta
from collections import defaultdict, Counter
from itertools import combinations
import warnings
warnings.filterwarnings('ignore')

print("="*80)
print("СОЗДАНИЕ ТАБЛИЦ ДЛЯ ДЕТЕКЦИИ МОШЕННИЧЕСТВА")
print("="*80)

conn = sqlite3.connect('goszakup_fraud_db.sqlite')
cursor = conn.cursor()

# =============================================================================
# ТАБЛИЦА 1: АНОМАЛИИ СРОКОВ (fraud_timeline_anomalies)
# =============================================================================

print("\n### 1. Создание fraud_timeline_anomalies (аномалии сроков)...")

cursor.execute("""
CREATE TABLE IF NOT EXISTS fraud_timeline_anomalies (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    contract_id INTEGER,
    contract_number TEXT,
    supplier_biin REAL,
    supplier_name TEXT,

    -- Даты
    announce_date TEXT,
    contract_date TEXT,
    finish_date TEXT,

    -- Сроки (в днях)
    tender_duration_days INTEGER,  -- От объявления до подписания
    execution_duration_days INTEGER,  -- Срок исполнения договора

    -- Статистика по категории
    category TEXT,  -- Категория закупки
    avg_tender_duration REAL,  -- Средний срок тендера в категории
    avg_execution_duration REAL,  -- Средний срок исполнения в категории

    -- Отклонения от нормы (в %)
    tender_deviation_pct REAL,  -- Отклонение срока тендера от нормы
    execution_deviation_pct REAL,  -- Отклонение срока исполнения от нормы

    -- Флаги аномалий (0=норма, 1=аномалия)
    is_tender_anomaly INTEGER,  -- 1 если срок тендера аномальный
    is_execution_anomaly INTEGER,  -- 1 если срок исполнения аномальный
    is_critical INTEGER,  -- 1 если оба срока аномальные

    contract_sum REAL
)
""")

print("✅ Таблица fraud_timeline_anomalies создана")

# Загружаем данные для анализа сроков
print("📊 Загрузка данных о договорах и лотах...")

df_contracts = pd.read_sql("""
    SELECT
        c.id as contract_id,
        c.contract_number,
        c.supplier_biin,
        c.contract_sum_wnds as contract_sum,
        c.crdate as contract_date,
        c.index_date as finish_date,
        l.name_ru as lot_name,
        l.index_date as announce_date,
        l.amount
    FROM contracts c
    LEFT JOIN lots l ON c.trd_buy_id = l.trd_buy_id
    WHERE c.crdate IS NOT NULL AND l.index_date IS NOT NULL
    LIMIT 50000
""", conn)

print(f"   Загружено договоров: {len(df_contracts):,}")

# Анализ сроков
print("🔍 Анализ сроков тендеров и исполнения...")

timeline_data = []

# Определяем категории по ключевым словам
def get_category(name):
    if not name or pd.isna(name):
        return "Прочее"
    name_lower = str(name).lower()
    if any(word in name_lower for word in ["строительство", "ремонт", "реконструкция"]):
        return "Строительство"
    elif any(word in name_lower for word in ["оборудование", "техника", "компьютер"]):
        return "Оборудование"
    elif any(word in name_lower for word in ["услуги", "консультация", "обслуживание"]):
        return "Услуги"
    elif any(word in name_lower for word in ["медицин", "лекарств", "препарат"]):
        return "Медицина"
    elif any(word in name_lower for word in ["продукты", "питание", "продовольст"]):
        return "Продукты"
    else:
        return "Прочее"

df_contracts['category'] = df_contracts['lot_name'].apply(get_category)

# Рассчитываем сроки
for idx, row in df_contracts.iterrows():
    try:
        announce_date = pd.to_datetime(row['announce_date'])
        contract_date = pd.to_datetime(row['contract_date'])

        tender_duration = (contract_date - announce_date).days

        # Срок исполнения (если есть дата завершения)
        execution_duration = None
        if pd.notna(row['finish_date']):
            finish_date = pd.to_datetime(row['finish_date'])
            execution_duration = (finish_date - contract_date).days

        # Пропускаем некорректные данные
        if tender_duration < 0 or (execution_duration is not None and execution_duration < 0):
            continue

        timeline_data.append({
            'contract_id': row['contract_id'],
            'contract_number': row['contract_number'],
            'supplier_biin': row['supplier_biin'],
            'announce_date': announce_date,
            'contract_date': contract_date,
            'finish_date': row['finish_date'],
            'tender_duration_days': tender_duration,
            'execution_duration_days': execution_duration,
            'category': row['category'],
            'contract_sum': row['contract_sum']
        })
    except:
        continue

df_timeline = pd.DataFrame(timeline_data)
print(f"   Обработано записей с корректными сроками: {len(df_timeline):,}")

# Рассчитываем средние по категориям
category_stats = df_timeline.groupby('category').agg({
    'tender_duration_days': ['mean', 'std'],
    'execution_duration_days': ['mean', 'std']
}).round(2)

print("\n📈 Статистика сроков по категориям:")
print(category_stats)

# Добавляем статистику и флаги аномалий
for idx, row in df_timeline.iterrows():
    cat = row['category']

    # Средние значения для категории
    avg_tender = category_stats.loc[cat, ('tender_duration_days', 'mean')]
    std_tender = category_stats.loc[cat, ('tender_duration_days', 'std')]

    # Отклонение срока тендера
    tender_deviation = ((row['tender_duration_days'] - avg_tender) / avg_tender * 100) if avg_tender > 0 else 0

    # Аномалия если отклонение больше 50% или меньше -50%
    is_tender_anomaly = 1 if abs(tender_deviation) > 50 else 0

    # Для срока исполнения
    execution_deviation = 0
    is_execution_anomaly = 0
    if pd.notna(row['execution_duration_days']):
        avg_execution = category_stats.loc[cat, ('execution_duration_days', 'mean')]
        if avg_execution > 0:
            execution_deviation = ((row['execution_duration_days'] - avg_execution) / avg_execution * 100)
            is_execution_anomaly = 1 if abs(execution_deviation) > 50 else 0

    df_timeline.loc[idx, 'avg_tender_duration'] = avg_tender
    df_timeline.loc[idx, 'avg_execution_duration'] = category_stats.loc[cat, ('execution_duration_days', 'mean')]
    df_timeline.loc[idx, 'tender_deviation_pct'] = round(tender_deviation, 2)
    df_timeline.loc[idx, 'execution_deviation_pct'] = round(execution_deviation, 2)
    df_timeline.loc[idx, 'is_tender_anomaly'] = is_tender_anomaly
    df_timeline.loc[idx, 'is_execution_anomaly'] = is_execution_anomaly
    df_timeline.loc[idx, 'is_critical'] = 1 if (is_tender_anomaly and is_execution_anomaly) else 0

# Сохраняем в БД
df_timeline['supplier_name'] = None  # Заполним позже через JOIN

df_timeline[['contract_id', 'contract_number', 'supplier_biin', 'supplier_name',
             'announce_date', 'contract_date', 'finish_date',
             'tender_duration_days', 'execution_duration_days',
             'category', 'avg_tender_duration', 'avg_execution_duration',
             'tender_deviation_pct', 'execution_deviation_pct',
             'is_tender_anomaly', 'is_execution_anomaly', 'is_critical',
             'contract_sum']].to_sql('fraud_timeline_anomalies', conn, if_exists='replace', index=False)

anomalies_count = len(df_timeline[df_timeline['is_critical'] == 1])
print(f"✅ Сохранено {len(df_timeline):,} записей ({anomalies_count:,} критических аномалий)")

# =============================================================================
# ТАБЛИЦА 2: КАРТЕЛЬНЫЕ ГРУППЫ (fraud_cartel_groups)
# =============================================================================

print("\n### 2. Создание fraud_cartel_groups (картельные группы)...")

cursor.execute("""
CREATE TABLE IF NOT EXISTS fraud_cartel_groups (
    id INTEGER PRIMARY KEY AUTOINCREMENT,

    -- Идентификация картеля
    cartel_hash TEXT,  -- Хэш для группировки одного картеля
    cartel_size INTEGER,  -- Размер картеля (количество компаний)

    -- Компании в картеле
    supplier_biin REAL,
    supplier_name TEXT,

    -- Статистика встреч
    total_lots_together INTEGER,  -- Сколько раз встречались вместе
    total_lots_won INTEGER,  -- Сколько лотов выиграли из встреч
    win_rate_pct REAL,  -- Процент побед

    -- Другие участники картеля (через запятую)
    other_cartel_members TEXT,

    -- Финансовые показатели
    total_sum_won REAL,  -- Общая сумма выигранных контрактов
    avg_contract_sum REAL,  -- Средняя сумма контракта

    -- Флаги
    is_active_cartel INTEGER,  -- 1 если встречались в последние 6 месяцев
    suspicion_level INTEGER  -- 1=низкий, 2=средний, 3=высокий (5+ встреч)
)
""")

print("✅ Таблица fraud_cartel_groups создана")

# Загружаем данные о всех участниках лотов
print("📊 Загрузка данных об участниках лотов...")

# Получаем всех участников через contracts
df_participants = pd.read_sql("""
    SELECT
        l.id as lot_id,
        l.trd_buy_id,
        l.index_date as publish_date,
        c.supplier_biin,
        c.contract_sum_wnds,
        c.ref_contract_status_id,
        c.crdate
    FROM lots l
    INNER JOIN contracts c ON l.trd_buy_id = c.trd_buy_id
    WHERE c.supplier_biin IS NOT NULL
    LIMIT 100000
""", conn)

print(f"   Загружено участников: {len(df_participants):,}")

# Группируем по лотам
print("🔍 Поиск картельных групп (3+ компании в 5+ лотах)...")

lot_participants = defaultdict(set)
for idx, row in df_participants.iterrows():
    lot_participants[row['trd_buy_id']].add(int(row['supplier_biin']) if pd.notna(row['supplier_biin']) else 0)

# Ищем комбинации компаний, которые встречаются вместе
supplier_combinations = defaultdict(list)  # {(supplier1, supplier2, ...): [lot_ids]}

for lot_id, suppliers in lot_participants.items():
    if len(suppliers) >= 3:  # Минимум 3 компании
        # Создаем все возможные комбинации по 3+ компаний
        for size in range(3, min(len(suppliers) + 1, 6)):  # Максимум 5 компаний в группе
            for combo in combinations(sorted(suppliers), size):
                supplier_combinations[combo].append(lot_id)

# Фильтруем: оставляем только те, что встречались минимум 5 раз
print("🎯 Фильтрация: минимум 5 встреч...")

cartels = []
for combo, lot_ids in supplier_combinations.items():
    if len(lot_ids) >= 5:  # Минимум 5 лотов
        # Создаем хэш для картеля
        cartel_hash = hash(combo)

        # Для каждой компании в картеле создаем запись
        for supplier in combo:
            other_members = [str(int(s)) for s in combo if s != supplier]

            # Считаем статистику по этой компании в этих лотах
            supplier_data = df_participants[
                (df_participants['supplier_biin'] == supplier) &
                (df_participants['trd_buy_id'].isin(lot_ids))
            ]

            total_won = len(supplier_data)
            total_sum = supplier_data['contract_sum_wnds'].sum()
            avg_sum = supplier_data['contract_sum_wnds'].mean()

            # Проверяем активность (последние 6 месяцев)
            recent_contracts = supplier_data[pd.to_datetime(supplier_data['crdate']) > pd.Timestamp.now() - pd.Timedelta(days=180)]
            is_active = 1 if len(recent_contracts) > 0 else 0

            # Уровень подозрения
            if len(lot_ids) >= 10:
                suspicion = 3  # Высокий
            elif len(lot_ids) >= 7:
                suspicion = 2  # Средний
            else:
                suspicion = 1  # Низкий

            cartels.append({
                'cartel_hash': str(cartel_hash),
                'cartel_size': len(combo),
                'supplier_biin': supplier,
                'supplier_name': None,  # Заполним позже
                'total_lots_together': len(lot_ids),
                'total_lots_won': total_won,
                'win_rate_pct': round((total_won / len(lot_ids) * 100), 2) if len(lot_ids) > 0 else 0,
                'other_cartel_members': ', '.join(other_members),
                'total_sum_won': total_sum,
                'avg_contract_sum': avg_sum,
                'is_active_cartel': is_active,
                'suspicion_level': suspicion
            })

if len(cartels) > 0:
    df_cartels = pd.DataFrame(cartels)
    print(f"   Найдено картельных записей: {len(df_cartels):,}")
    print(f"   Уникальных картелей: {df_cartels['cartel_hash'].nunique():,}")

    df_cartels.to_sql('fraud_cartel_groups', conn, if_exists='replace', index=False)
    print(f"✅ Сохранено {len(df_cartels):,} записей о картелях")
else:
    print("⚠️ Картели не найдены (в данных 1 поставщик на лот - недостаточно для анализа)")
    # Создаем пустую таблицу
    cursor.execute("DELETE FROM fraud_cartel_groups")
    print("✅ Таблица создана (пустая)")

# =============================================================================
# ТАБЛИЦА 3: ПУШЕЧНОЕ МЯСО (fraud_cannon_fodder)
# =============================================================================

print("\n### 3. Создание fraud_cannon_fodder (пушечное мясо)...")

cursor.execute("""
CREATE TABLE IF NOT EXISTS fraud_cannon_fodder (
    id INTEGER PRIMARY KEY AUTOINCREMENT,

    -- Жертва (пушечное мясо)
    victim_biin REAL,
    victim_name TEXT,

    -- Победитель (кто всегда выигрывает)
    winner_biin REAL,
    winner_name TEXT,

    -- Статистика встреч
    total_meetings INTEGER,  -- Сколько раз встречались в одних лотах
    victim_wins INTEGER,  -- Сколько раз жертва выиграла
    winner_wins INTEGER,  -- Сколько раз победитель выиграл

    -- Проценты
    victim_win_rate_pct REAL,  -- Процент побед жертвы
    winner_win_rate_pct REAL,  -- Процент побед победителя

    -- Финансы
    total_sum_lost REAL,  -- Общая сумма проигранных контрактов
    avg_contract_sum REAL,  -- Средняя сумма контракта

    -- Флаги
    is_systematic INTEGER,  -- 1 если встречались 10+ раз
    is_active INTEGER,  -- 1 если встречи в последние 6 месяцев
    confidence_score REAL  -- Уверенность (0-100), высокая если жертва почти всегда проигрывает
)
""")

print("✅ Таблица fraud_cannon_fodder создана")

print("📊 Анализ паттернов побед/поражений...")

# Для каждого лота определяем победителя (у кого есть контракт со статусом "Действует" или "Исполнен")
lot_winners = {}
lot_all_participants = defaultdict(set)

for idx, row in df_participants.iterrows():
    lot_id = row['trd_buy_id']
    supplier = int(row['supplier_biin']) if pd.notna(row['supplier_biin']) else 0

    lot_all_participants[lot_id].add(supplier)

    # Победитель - у кого есть контракт (независимо от статуса)
    if lot_id not in lot_winners:
        lot_winners[lot_id] = supplier

print(f"   Найдено лотов с победителями: {len(lot_winners):,}")

# Анализ пар: кто с кем встречается и кто побеждает
print("🔍 Поиск паттернов 'пушечного мяса'...")

pair_stats = defaultdict(lambda: {'meetings': 0, 'victim_wins': 0, 'winner_wins': 0, 'sums': []})

for lot_id, participants in lot_all_participants.items():
    if len(participants) < 2:
        continue

    winner = lot_winners.get(lot_id)
    if not winner:
        continue

    # Для каждой пары участников
    for p1, p2 in combinations(participants, 2):
        # Определяем кто победитель в этой паре
        if winner == p1:
            key = (p2, p1)  # (жертва, победитель)
            pair_stats[key]['meetings'] += 1
            pair_stats[key]['winner_wins'] += 1
        elif winner == p2:
            key = (p1, p2)  # (жертва, победитель)
            pair_stats[key]['meetings'] += 1
            pair_stats[key]['winner_wins'] += 1
        else:
            # Победитель не из этой пары
            continue

        # Добавляем сумму контракта
        contract_sum = df_participants[
            (df_participants['trd_buy_id'] == lot_id) &
            (df_participants['supplier_biin'] == winner)
        ]['contract_sum_wnds'].values

        if len(contract_sum) > 0:
            pair_stats[key]['sums'].append(contract_sum[0])

# Фильтруем: оставляем только систематические случаи (5+ встреч, где один почти всегда проигрывает)
cannon_fodder_data = []

for (victim, winner), stats in pair_stats.items():
    meetings = stats['meetings']
    winner_wins = stats['winner_wins']
    victim_wins = meetings - winner_wins

    if meetings < 5:  # Минимум 5 встреч
        continue

    winner_win_rate = (winner_wins / meetings * 100) if meetings > 0 else 0
    victim_win_rate = (victim_wins / meetings * 100) if meetings > 0 else 0

    # Пушечное мясо: если победитель выигрывает >70% встреч
    if winner_win_rate < 70:
        continue

    total_sum = sum(stats['sums']) if stats['sums'] else 0
    avg_sum = np.mean(stats['sums']) if stats['sums'] else 0

    # Confidence: насколько систематично (100% = всегда проигрывает)
    confidence = winner_win_rate

    cannon_fodder_data.append({
        'victim_biin': victim,
        'victim_name': None,
        'winner_biin': winner,
        'winner_name': None,
        'total_meetings': meetings,
        'victim_wins': victim_wins,
        'winner_wins': winner_wins,
        'victim_win_rate_pct': round(victim_win_rate, 2),
        'winner_win_rate_pct': round(winner_win_rate, 2),
        'total_sum_lost': total_sum,
        'avg_contract_sum': avg_sum,
        'is_systematic': 1 if meetings >= 10 else 0,
        'is_active': 0,  # TODO: проверить по датам
        'confidence_score': round(confidence, 2)
    })

if len(cannon_fodder_data) > 0:
    df_cannon = pd.DataFrame(cannon_fodder_data)
    print(f"   Найдено паттернов 'пушечного мяса': {len(df_cannon):,}")

    df_cannon.to_sql('fraud_cannon_fodder', conn, if_exists='replace', index=False)
    print(f"✅ Сохранено {len(df_cannon):,} записей")
else:
    print("⚠️ Паттерны 'пушечного мяса' не найдены (1 поставщик на лот)")
    cursor.execute("DELETE FROM fraud_cannon_fodder")
    print("✅ Таблица создана (пустая)")

# =============================================================================
# ТАБЛИЦА 4: АНОМАЛИИ ЦЕН (fraud_price_anomalies)
# =============================================================================

print("\n### 4. Создание fraud_price_anomalies (аномалии цен)...")

cursor.execute("""
CREATE TABLE IF NOT EXISTS fraud_price_anomalies (
    id INTEGER PRIMARY KEY AUTOINCREMENT,

    contract_id INTEGER,
    contract_number TEXT,
    lot_id INTEGER,

    -- Поставщик
    supplier_biin REAL,
    supplier_name TEXT,

    -- Цены
    contract_sum REAL,
    market_price REAL,  -- Рыночная цена (среднее по категории)

    -- Категория
    category TEXT,

    -- Отклонение от рынка
    price_deviation_pct REAL,  -- Отклонение в процентах (-10, +20, и т.д.)

    -- Флаг аномалии
    is_anomaly INTEGER,  -- 1 если отклонение больше ±10%
    anomaly_type TEXT,  -- "OVERPRICED" (дороже) или "UNDERPRICED" (дешевле)

    -- Риск
    risk_level INTEGER,  -- 1=низкий (10-20%), 2=средний (20-50%), 3=высокий (>50%)

    contract_date TEXT
)
""")

print("✅ Таблица fraud_price_anomalies создана")

print("📊 Загрузка данных о ценах...")

df_prices = pd.read_sql("""
    SELECT
        c.id as contract_id,
        c.contract_number,
        c.supplier_biin,
        c.contract_sum_wnds as contract_sum,
        c.crdate as contract_date,
        l.id as lot_id,
        l.name_ru as lot_name,
        l.amount
    FROM contracts c
    LEFT JOIN lots l ON c.trd_buy_id = l.trd_buy_id
    WHERE c.contract_sum_wnds IS NOT NULL AND c.contract_sum_wnds > 0
    LIMIT 50000
""", conn)

print(f"   Загружено контрактов: {len(df_prices):,}")

# Определяем категории
df_prices['category'] = df_prices['lot_name'].apply(get_category)

# Рассчитываем рыночные цены (медиана по категории)
print("🔍 Расчет рыночных цен по категориям...")

market_prices = df_prices.groupby('category')['contract_sum'].median().to_dict()

print("\n💰 Рыночные цены (медиана) по категориям:")
for cat, price in market_prices.items():
    print(f"   {cat}: {price:,.2f} тенге")

# Анализ отклонений
price_anomalies = []

for idx, row in df_prices.iterrows():
    category = row['category']
    contract_sum = row['contract_sum']
    market_price = market_prices.get(category, contract_sum)

    if market_price == 0:
        continue

    # Отклонение в процентах
    deviation = ((contract_sum - market_price) / market_price * 100)

    # Аномалия если отклонение больше ±10%
    is_anomaly = 1 if abs(deviation) > 10 else 0

    if is_anomaly:
        anomaly_type = "OVERPRICED" if deviation > 0 else "UNDERPRICED"

        # Уровень риска
        if abs(deviation) > 50:
            risk = 3
        elif abs(deviation) > 20:
            risk = 2
        else:
            risk = 1

        price_anomalies.append({
            'contract_id': row['contract_id'],
            'contract_number': row['contract_number'],
            'lot_id': row['lot_id'],
            'supplier_biin': row['supplier_biin'],
            'supplier_name': None,
            'contract_sum': contract_sum,
            'market_price': market_price,
            'category': category,
            'price_deviation_pct': round(deviation, 2),
            'is_anomaly': is_anomaly,
            'anomaly_type': anomaly_type,
            'risk_level': risk,
            'contract_date': row['contract_date']
        })

print(f"\n   Найдено ценовых аномалий: {len(price_anomalies):,}")

# Статистика по типам
if len(price_anomalies) > 0:
    df_price_anomalies = pd.DataFrame(price_anomalies)

    print("\n📊 Распределение аномалий:")
    print(df_price_anomalies['anomaly_type'].value_counts())
    print("\n📊 Распределение по уровням риска:")
    print(df_price_anomalies['risk_level'].value_counts())

    df_price_anomalies.to_sql('fraud_price_anomalies', conn, if_exists='replace', index=False)
    print(f"✅ Сохранено {len(df_price_anomalies):,} записей")
else:
    print("⚠️ Ценовые аномалии не найдены")
    cursor.execute("DELETE FROM fraud_price_anomalies")
    print("✅ Таблица создана (пустая)")

# =============================================================================
# ФИНАЛЬНАЯ СТАТИСТИКА
# =============================================================================

print("\n" + "="*80)
print("ИТОГОВАЯ СТАТИСТИКА")
print("="*80)

tables_info = [
    ('fraud_timeline_anomalies', 'Аномалии сроков'),
    ('fraud_cartel_groups', 'Картельные группы'),
    ('fraud_cannon_fodder', 'Пушечное мясо'),
    ('fraud_price_anomalies', 'Аномалии цен')
]

for table_name, description in tables_info:
    count = cursor.execute(f"SELECT COUNT(*) FROM {table_name}").fetchone()[0]
    print(f"✅ {description:30} ({table_name}): {count:,} записей")

conn.commit()
conn.close()

print("\n" + "="*80)
print("ВСЕ ТАБЛИЦЫ СОЗДАНЫ И ЗАПОЛНЕНЫ!")
print("="*80)
