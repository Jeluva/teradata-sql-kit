SEL TOP 5 cliente, monto FROM ventas ORDER BY monto DESC;
SEL pais, COUNT(*) FROM ventas GROUP BY 1 MINUS SEL 'XX', 0;
SEL id, monto FROM ventas QUALIFY ROW_NUMBER() OVER (PARTITION BY pais ORDER BY monto DESC) = 1;
