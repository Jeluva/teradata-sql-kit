# teradata-sql-kit

Proyecto de práctica: una CLI chica en Python (solo librería estándar) para preparar y revisar SQL de **Teradata**.

## Qué hace

`tdkit.py` tiene cuatro subcomandos:

- `infer`: lee un CSV y genera un `CREATE MULTISET TABLE` con tipos de Teradata (`BYTEINT`/`SMALLINT`/`INTEGER`/`BIGINT`, `DECIMAL(p,s)`, `DATE`, `TIMESTAMP(0)`, `VARCHAR ... CHARACTER SET UNICODE`), `NOT NULL` donde no hay vacíos y un `UNIQUE PRIMARY INDEX` sobre la primera columna entera con valores únicos (si no hay, `NO PRIMARY INDEX`).
- `load`: genera un script BTEQ (`.IMPORT VARTEXT` + `USING ... INSERT`) para cargar ese CSV en la tabla.
- `lint`: avisa de cosas de otros motores que Teradata no soporta o trata distinto (`LIMIT`, `SERIAL`, `JSONB`, `TEXT`, `BOOLEAN`, `ON CONFLICT`, `ILIKE`, casts con `::`, `SELECT *`, `CREATE TABLE` sin `MULTISET` ni `PRIMARY INDEX`). Devuelve código 1 si hay avisos.
- `ansi`: traduce de forma aproximada SQL de Teradata a SQL más estándar (`SEL`→`SELECT`, `MINUS`→`EXCEPT`, `SELECT TOP n`→`LIMIT n`, saca `MULTISET`, `PRIMARY INDEX`, `CHARACTER SET`, etc.).

## Cómo correrlo

Requiere Python 3.9 o superior, sin dependencias.

```bash
python3 tdkit.py infer examples/ventas.csv --table ventas
python3 tdkit.py load examples/ventas.csv --table ventas
python3 tdkit.py lint examples/postgres.sql
python3 tdkit.py ansi examples/teradata.sql
python3 -m unittest discover -s tests
```

## Limitaciones (importante)

- **No se conecta a Teradata**: solo genera y revisa texto. Teradata no tiene versión local para Linux arm64 y las opciones en la nube piden registro con verificación, así que **no probé el SQL ni el script BTEQ contra un Teradata real**. Están escritos según la documentación; revisalos antes de ejecutarlos (el `.LOGON` del script lleva datos ficticios).
- `lint` y `ansi` usan expresiones regulares, no un parser: pueden tener falsos positivos/negativos. `ansi` no traduce `QUALIFY` (solo avisa).
- La inferencia de tipos y el `PRIMARY INDEX` son heurísticas básicas.
