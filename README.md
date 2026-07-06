# ⚡ Dashboard Electro Ucayali S.A. — v2 Light

Panel de control ejecutivo para el análisis energético de Electro Ucayali S.A., empresa distribuidora de energía eléctrica en la región Ucayali, Perú.

Interfaz clara (light mode) con navegación por tabs superiores y filtros globales en fila horizontal.

---

## Módulos

| Tab | Descripción |
|-----|-------------|
| ⚡ Consumo | Evolución mensual de kWh, estacionalidad y facturación |
| 🗺️ Geografía | Distribución territorial por provincia y distrito |
| 💰 Tarifas | Estructura tarifaria y precio implícito por segmento |
| 👥 Clientes | Cartera de titulares, antigüedad y estado de cuenta |
| 📈 Eficiencia | KPIs operacionales, ticket promedio y heatmap estacional |
| 🔮 Proyección | Tendencia y proyección de demanda a 3, 6 o 12 meses |

Cada módulo permite exportar un **reporte PDF** con gráficos y conclusiones ejecutivas.

---

## Requisitos previos

- Python 3.11 o superior
- Una base de datos en [Supabase](https://supabase.com) con las tres tablas del proyecto
- La clave `anon` de tu proyecto Supabase (con políticas RLS de solo lectura)

---

## Instalación

### 1. Crear entorno virtual e instalar dependencias

```bash
python -m venv .venv

# Windows
.venv\Scripts\activate

# Mac / Linux
source .venv/bin/activate

pip install -r requirements.txt
```

### 3. Configurar credenciales

Crear el archivo `.streamlit/secrets.toml` con tus credenciales de Supabase:

```toml
SUPABASE_URL = "https://<tu-proyecto>.supabase.co"
SUPABASE_KEY = "<tu-clave-anon>"
```

> ⚠️ Este archivo está en `.gitignore` — nunca lo subas al repositorio.

### 4. Ejecutar

```bash
streamlit run main.py
```

La app abre automáticamente en `http://localhost:8501`

---

## Estructura de base de datos

El dashboard requiere tres tablas en Supabase. El SQL completo para crearlas:

```sql
CREATE TABLE eluc_resumen (
    id                  bigserial PRIMARY KEY,
    departamento        text,
    provincia           text,
    distrito            text,
    tarifa              text,
    periodo             text,        -- formato YYYYMM, ej: '202501'
    consumo_kwh         numeric,
    facturacion         numeric,
    status_cliente      text,
    n_titulares         integer,
    titulares_mas_10    integer,
    titulares_5_10      integer,
    titulares_menos_5   integer,
    titulares_con_corte integer,
    altas_antes_2000    integer,
    altas_2000s         integer,
    altas_2010s         integer,
    altas_2020s         integer
);

CREATE TABLE eluc_altas_por_anio (
    id      bigserial PRIMARY KEY,
    anio    integer,
    n_altas integer
);

CREATE TABLE eluc_totales (
    id    bigserial PRIMARY KEY,
    clave text,
    valor integer
);
```

Ejecutar en **Supabase → SQL Editor**.

---

## Deploy en Streamlit Cloud

1. Subir el repositorio a GitHub
2. Entrar a [share.streamlit.io](https://share.streamlit.io) con tu cuenta de GitHub
3. Crear una nueva app:
   - **Repository:** tu repositorio
   - **Branch:** `main`
   - **Main file path:** `main.py`
4. En **Advanced settings → Secrets**, agregar:

```toml
SUPABASE_URL = "https://<tu-proyecto>.supabase.co"
SUPABASE_KEY = "<tu-clave-anon>"
```

5. Hacer clic en **Deploy**

Cada `git push` a `main` actualiza la app automáticamente.

---

## Stack tecnológico

| Capa | Tecnología |
|------|------------|
| Frontend | Streamlit |
| Base de datos | Supabase (PostgreSQL) |
| Visualizaciones | Plotly |
| Reportes PDF | ReportLab + pypdf |
| Lenguaje | Python 3.11+ |
