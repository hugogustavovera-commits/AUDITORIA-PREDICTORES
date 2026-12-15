"""
CONFIGURACION POR ACTIVO.  Para agregar un activo nuevo: copiar un bloque, cambiar los nombres
y poner sus CSV (H1 y H4, ideal 5 años) en la carpeta de datos.  El resto del sistema no se toca.
"""
HORIZONTES = [1, 2, 4, 6]        # horas (velas H1) para los rangos
VENTANAS   = [2, 4, 6]           # horas para las barreras +-1 ATR
EMBARGO_HORAS = 6
CALIBRACION_DIAS = 365           # el ultimo año se reserva para calibrar (nunca para entrenar)

ACTIVOS = {
    "BTC": dict(
        simbolo_csv="BTCUSDm",   # nombre base de los archivos: BTCUSDm_H1.csv, BTCUSDm_H4.csv, BTCUSDm_M5.csv
        simbolo_mt5="BTCUSDm",   # simbolo en Exness MT5
        costo_pct=0.0003,        # ida y vuelta, fraccion del precio (0.03%)
        punto=0.01,
    ),
    "XAU": dict(
        simbolo_csv="XAUUSDm",
        simbolo_mt5="XAUUSDm",
        costo_pct=None,          # None = se estima solo con el spread del CSV (2 x spread mediano reciente)
        punto=0.001,             # tamaño del punto: verificar en MT5 (Especificacion del simbolo)
    ),
}
