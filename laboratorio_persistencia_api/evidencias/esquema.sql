CREATE TABLE IF NOT EXISTS registros (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    fecha TEXT NOT NULL,
    dispositivo_id TEXT NOT NULL,
    gas_adc INTEGER NOT NULL CHECK (gas_adc BETWEEN 0 AND 4095),
    temperatura_c REAL NOT NULL CHECK (temperatura_c BETWEEN -40 AND 80),
    humedad_pct REAL NOT NULL CHECK (humedad_pct BETWEEN 0 AND 100),
    clasificacion TEXT NOT NULL CHECK (clasificacion IN ('NORMAL', 'ADVERTENCIA', 'PELIGRO')),
    alarma_activa INTEGER NOT NULL CHECK (alarma_activa IN (0, 1)),
    buzzer_silenciado INTEGER NOT NULL CHECK (buzzer_silenciado IN (0, 1)),
    umbral_gas INTEGER CHECK (umbral_gas BETWEEN 1501 AND 4095)
);
CREATE INDEX IF NOT EXISTS idx_registros_fecha ON registros (fecha);
CREATE TABLE IF NOT EXISTS eventos (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    fecha TEXT NOT NULL,
    tipo TEXT NOT NULL,
    detalle TEXT
);
