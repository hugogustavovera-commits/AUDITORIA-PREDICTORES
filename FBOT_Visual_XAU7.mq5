//+------------------------------------------------------------------+
//|  FBOT_Visual_XAU.mq5                                             |
//|  Indicador VISUAL (sin OrderSend / sin CTrade)                   |
//|  EMA 9/20/50 + Zonas S/R + BOS + Sweeps + Flechas + Alertas      |
//|  Señales solo en velas CERRADAS (sin repaint)                    |
//|  + Operaciones visuales: SL, TP1-TP4 (Fibonacci) y seguimiento   |
//|  NO envia ordenes: solo dibuja y registra resultados             |
//+------------------------------------------------------------------+
#property copyright "Indicador visual"
#property version   "1.30"
#property indicator_chart_window
#property indicator_buffers 6
#property indicator_plots   5

#property indicator_label1  "EMA 9"
#property indicator_type1   DRAW_LINE
#property indicator_color1  clrDodgerBlue
#property indicator_width1  1

#property indicator_label2  "EMA 20"
#property indicator_type2   DRAW_LINE
#property indicator_color2  clrOrange
#property indicator_width2  1

#property indicator_label3  "EMA 50"
#property indicator_type3   DRAW_LINE
#property indicator_color3  clrMagenta
#property indicator_width3  2

#property indicator_label4  "COMPRA"
#property indicator_type4   DRAW_ARROW
#property indicator_color4  clrLime
#property indicator_width4  3

#property indicator_label5  "VENTA"
#property indicator_type5   DRAW_ARROW
#property indicator_color5  clrRed
#property indicator_width5  3

//--- Parametros
input int    InpEma1        = 9;      // EMA rapida
input int    InpEma2        = 20;     // EMA media
input int    InpEma3        = 50;     // EMA lenta
input int    InpAtrPeriod   = 14;     // Periodo ATR (separacion de flechas)
input int    InpSwing       = 3;      // Fuerza del swing (velas a cada lado)
input int    InpMaxBars     = 5000;   // Velas a analizar hacia atras
input bool   InpSignalBOS   = true;   // BOS (continuacion) genera señal
input bool   InpSignalCHoCH = true;   // CHoCH (posible cambio) genera señal
input bool   InpShowArrows  = true;   // Mostrar flechas COMPRA/VENTA (false = solo recuadros)
input bool   InpShowTags    = true;   // Etiqueta del tipo de señal junto a la flecha
input bool   InpShowBOS     = true;   // Mostrar lineas BOS / CHoCH
input bool   InpShowSweeps  = true;   // Mostrar sweeps
input bool   InpShowZones   = true;   // Mostrar zonas S/R
input ENUM_TIMEFRAMES InpZoneTF = PERIOD_M15; // TF de las zonas S/R
input int    InpZoneSwing   = 3;      // Fuerza swing para zonas
input int    InpMaxZones    = 4;      // Zonas maximas (por lado)
input double InpZoneWidth   = 0.5;    // Grosor zona (x rango medio de vela del TF de zonas)
input int    InpZoneExtend  = 30;     // Velas a extender zona hacia la derecha
input bool   InpShowPanel   = true;   // Panel de sesgo H4/H1/M15/M5
input bool   InpAlertPopup  = true;   // Alerta en pantalla
input bool   InpAlertPush   = true;   // Notificacion al movil
input bool   InpAlertSound  = true;   // Sonido

input group "=== Filtros XAU ==="
input bool   InpUseSession = false; // Solo señales dentro del horario (false = todo el dia)
input int    InpSessStart  = 7;     // Hora inicio (hora del servidor)
input int    InpSessEnd    = 21;    // Hora fin (Londres + Nueva York)
input bool   InpSkipGap    = true;  // Ignorar señal tras un hueco (apertura semanal / pausa diaria)
input int    InpMaxSpread  = 0;     // Spread maximo en puntos (0 = sin filtro)

input group "=== Operaciones visuales (SL / TP Fibonacci) ==="
input bool   InpShowTrades    = true;   // Dibujar operaciones por cada flecha
input int    InpMaxTradesShown= 3;      // Ultimas operaciones dibujadas
input bool   InpFillBoxes     = false;  // Rellenar zona de riesgo (tapa velas/grilla)
input double InpSLBuffer      = 0.2;    // Colchon del SL (x ATR) mas alla de la estructura
input double InpSLMinAtr      = 0.8;    // SL minimo (x ATR)
input double InpSLMaxAtr      = 3.0;    // SL maximo (x ATR)
input double InpLegMinAtr     = 1.5;    // Tramo Fibonacci minimo (x ATR)
input double InpLegMaxAtr     = 6.0;    // Tramo Fibonacci maximo (x ATR)
input double InpFib1          = 0.618;  // TP1 (x tramo)
input double InpFib2          = 1.0;    // TP2
input double InpFib3          = 1.618;  // TP3
input double InpFib4          = 2.618;  // TP4
input int    InpTradeMaxBars  = 150;    // Velas maximas de seguimiento (luego: sin objetivo)
input int    InpExtendBars    = 4;      // Velas extra a la derecha (operacion abierta)
input color  InpColBuy        = clrLimeGreen; // Color compras
input color  InpColSell       = clrCrimson;   // Color ventas
input color  InpColDone       = clrGray;      // Color operaciones finalizadas

input group "=== SL escalonado (sube detras de los TP) ==="
input bool   InpTrail      = false;  // Al tocar TPn, el SL sube al TP anterior
input int    InpTrailStart = 2;      // Desde que TP empieza (2 = al TP2 el SL va al TP1; 1 = al TP1 el SL va a la entrada)

#define PFX  "FBV_"
#define PFX2 "FBT_"   // objetos de operaciones (se reconstruyen sin perder historial)

struct STrade
{
   int      dir;          // 1 compra, -1 venta
   int      bar;          // indice de la vela de la señal
   datetime t0;           // hora de la vela de la señal
   string   tag;          // SWEEP / BOS / CHoCH
   double   entry, sl;
   double   tp[4];        // niveles FIJOS (no cambian despues de la señal)
   bool     tpHit[4];
   datetime tpTime[4];
   bool     slHit;
   bool     protHit;      // cerro en un SL ya subido (con ganancia)
   double   slNow;        // SL vigente (cambia si InpTrail)
   datetime slTime;
   bool     retrace;      // tras TP1 el precio volvio a la entrada
   double   maxFav;       // maximo avance a favor (precio)
   double   maxAdv;       // maximo retroceso en contra (precio)
   bool     finished;
   datetime tEnd;
   int      result;       // 0 en curso, 1..4 TP alcanzado, -1 SL, -2 sin objetivo
};
STrade g_tr[];
int g_stTP = 0, g_stSL = 0, g_stProt = 0, g_stNone = 0, g_stOpen = 0;

double bEma1[], bEma2[], bEma3[], bBuy[], bSell[], bAtr[];
datetime g_lastBar   = 0;
datetime g_lastAlert = 0;

//+------------------------------------------------------------------+
int OnInit()
{
   SetIndexBuffer(0, bEma1, INDICATOR_DATA);
   SetIndexBuffer(1, bEma2, INDICATOR_DATA);
   SetIndexBuffer(2, bEma3, INDICATOR_DATA);
   SetIndexBuffer(3, bBuy,  INDICATOR_DATA);
   SetIndexBuffer(4, bSell, INDICATOR_DATA);
   SetIndexBuffer(5, bAtr,  INDICATOR_CALCULATIONS);

   PlotIndexSetInteger(3, PLOT_ARROW, 233);
   PlotIndexSetInteger(4, PLOT_ARROW, 234);
   for(int i = 0; i < 5; i++)
      PlotIndexSetDouble(i, PLOT_EMPTY_VALUE, 0.0);

   IndicatorSetString(INDICATOR_SHORTNAME, "FBOT Visual XAU");
   return INIT_SUCCEEDED;
}

void OnDeinit(const int reason)
{
   ObjectsDeleteAll(0, PFX);
   ObjectsDeleteAll(0, PFX2);
   Comment("");
}

//+------------------------------------------------------------------+
//| Helpers                                                          |
//+------------------------------------------------------------------+
bool IsPivotHigh(const double &h[], int p, int s)
{
   for(int k = 1; k <= s; k++)
   {
      if(h[p - k] >= h[p]) return false;
      if(h[p + k] >  h[p]) return false;
   }
   return true;
}

bool IsPivotLow(const double &l[], int p, int s)
{
   for(int k = 1; k <= s; k++)
   {
      if(l[p - k] <= l[p]) return false;
      if(l[p + k] <  l[p]) return false;
   }
   return true;
}

bool IsPivotHighR(const MqlRates &r[], int p, int s)
{
   for(int k = 1; k <= s; k++)
   {
      if(r[p - k].high >= r[p].high) return false;
      if(r[p + k].high >  r[p].high) return false;
   }
   return true;
}

bool IsPivotLowR(const MqlRates &r[], int p, int s)
{
   for(int k = 1; k <= s; k++)
   {
      if(r[p - k].low <= r[p].low) return false;
      if(r[p + k].low <  r[p].low) return false;
   }
   return true;
}

string TFName(ENUM_TIMEFRAMES tf)
{
   string s = EnumToString(tf);
   StringReplace(s, "PERIOD_", "");
   return s;
}

void DrawLevel(string name, datetime t1, datetime t2, double price, color clr, ENUM_LINE_STYLE st, int w)
{
   if(ObjectFind(0, name) >= 0) return;
   ObjectCreate(0, name, OBJ_TREND, 0, t1, price, t2, price);
   ObjectSetInteger(0, name, OBJPROP_COLOR, clr);
   ObjectSetInteger(0, name, OBJPROP_STYLE, st);
   ObjectSetInteger(0, name, OBJPROP_WIDTH, w);
   ObjectSetInteger(0, name, OBJPROP_RAY_RIGHT, false);
   ObjectSetInteger(0, name, OBJPROP_SELECTABLE, false);
   ObjectSetInteger(0, name, OBJPROP_HIDDEN, true);
}

void DrawText(string name, datetime t, double price, string txt, color clr, ENUM_ANCHOR_POINT anc)
{
   if(ObjectFind(0, name) >= 0) return;
   ObjectCreate(0, name, OBJ_TEXT, 0, t, price);
   ObjectSetString(0, name, OBJPROP_TEXT, txt);
   ObjectSetInteger(0, name, OBJPROP_COLOR, clr);
   ObjectSetInteger(0, name, OBJPROP_FONTSIZE, 8);
   ObjectSetInteger(0, name, OBJPROP_ANCHOR, anc);
   ObjectSetInteger(0, name, OBJPROP_SELECTABLE, false);
   ObjectSetInteger(0, name, OBJPROP_HIDDEN, true);
}

//+------------------------------------------------------------------+
//| Sesgo de un TF: 1 alcista, -1 bajista, 0 neutro, 2 sin datos     |
//+------------------------------------------------------------------+
int BiasTF(ENUM_TIMEFRAMES tf)
{
   double c[];
   if(CopyClose(_Symbol, tf, 1, 200, c) < 60) return 2;
   int n = ArraySize(c);
   double a20 = 2.0 / (InpEma2 + 1), a50 = 2.0 / (InpEma3 + 1);
   double e20 = c[0], e50 = c[0];
   for(int i = 1; i < n; i++)
   {
      e20 = a20 * c[i] + (1 - a20) * e20;
      e50 = a50 * c[i] + (1 - a50) * e50;
   }
   if(c[n - 1] > e50 && e20 > e50) return 1;
   if(c[n - 1] < e50 && e20 < e50) return -1;
   return 0;
}

void PanelText(int row, string txt, color clr)
{
   string name = PFX + "PNL_" + IntegerToString(row);
   if(ObjectFind(0, name) < 0)
   {
      ObjectCreate(0, name, OBJ_LABEL, 0, 0, 0);
      ObjectSetInteger(0, name, OBJPROP_CORNER, CORNER_LEFT_UPPER);
      ObjectSetInteger(0, name, OBJPROP_XDISTANCE, 10);
      ObjectSetInteger(0, name, OBJPROP_YDISTANCE, 20 + row * 16);
      ObjectSetInteger(0, name, OBJPROP_FONTSIZE, 9);
      ObjectSetInteger(0, name, OBJPROP_SELECTABLE, false);
      ObjectSetInteger(0, name, OBJPROP_HIDDEN, true);
   }
   ObjectSetString(0, name, OBJPROP_TEXT, txt);
   ObjectSetInteger(0, name, OBJPROP_COLOR, clr);
}

void PanelLine(int row, ENUM_TIMEFRAMES tf)
{
   string name = PFX + "PNL_" + IntegerToString(row);
   int b = BiasTF(tf);
   string txt; color clr;
   if(b == 1)       { txt = "ALCISTA";  clr = clrLime; }
   else if(b == -1) { txt = "BAJISTA";  clr = clrRed; }
   else if(b == 0)  { txt = "NEUTRO";   clr = clrGold; }
   else             { txt = "cargando"; clr = clrSilver; }

   if(ObjectFind(0, name) < 0)
   {
      ObjectCreate(0, name, OBJ_LABEL, 0, 0, 0);
      ObjectSetInteger(0, name, OBJPROP_CORNER, CORNER_LEFT_UPPER);
      ObjectSetInteger(0, name, OBJPROP_XDISTANCE, 10);
      ObjectSetInteger(0, name, OBJPROP_YDISTANCE, 20 + row * 16);
      ObjectSetInteger(0, name, OBJPROP_FONTSIZE, 9);
      ObjectSetInteger(0, name, OBJPROP_SELECTABLE, false);
      ObjectSetInteger(0, name, OBJPROP_HIDDEN, true);
   }
   ObjectSetString(0, name, OBJPROP_TEXT, TFName(tf) + ": " + txt);
   ObjectSetInteger(0, name, OBJPROP_COLOR, clr);
}

//+------------------------------------------------------------------+
//| Zonas S/R desde InpZoneTF (solo las no rotas)                    |
//+------------------------------------------------------------------+
void DrawZones(datetime tLast)
{
   MqlRates r[];
   int n = CopyRates(_Symbol, InpZoneTF, 1, 400, r);
   if(n < 40) return;

   double avg = 0;
   for(int k = n - 14; k < n; k++) avg += r[k].high - r[k].low;
   avg /= 14.0;
   double w = avg * InpZoneWidth;

   int S = InpZoneSwing, cr = 0, cs = 0;
   datetime tEnd = tLast + (datetime)(PeriodSeconds(_Period) * InpZoneExtend);

   for(int p = n - 1 - S; p >= S && (cr < InpMaxZones || cs < InpMaxZones); p--)
   {
      if(cr < InpMaxZones && IsPivotHighR(r, p, S))
      {
         double top = r[p].high, bot = top - w;
         bool broken = false;
         for(int k = p + 1; k < n; k++)
            if(r[k].close > top) { broken = true; break; }
         if(!broken)
         {
            string nm = PFX + "RES_" + IntegerToString(cr);
            ObjectCreate(0, nm, OBJ_RECTANGLE, 0, r[p].time, top, tEnd, bot);
            ObjectSetInteger(0, nm, OBJPROP_COLOR, clrCrimson);
            ObjectSetInteger(0, nm, OBJPROP_FILL, true);
            ObjectSetInteger(0, nm, OBJPROP_BACK, true);
            ObjectSetInteger(0, nm, OBJPROP_SELECTABLE, false);
            ObjectSetInteger(0, nm, OBJPROP_HIDDEN, true);
            cr++;
         }
      }
      if(cs < InpMaxZones && IsPivotLowR(r, p, S))
      {
         double bot = r[p].low, top = bot + w;
         bool broken = false;
         for(int k = p + 1; k < n; k++)
            if(r[k].close < bot) { broken = true; break; }
         if(!broken)
         {
            string nm = PFX + "SUP_" + IntegerToString(cs);
            ObjectCreate(0, nm, OBJ_RECTANGLE, 0, r[p].time, top, tEnd, bot);
            ObjectSetInteger(0, nm, OBJPROP_COLOR, clrSeaGreen);
            ObjectSetInteger(0, nm, OBJPROP_FILL, true);
            ObjectSetInteger(0, nm, OBJPROP_BACK, true);
            ObjectSetInteger(0, nm, OBJPROP_SELECTABLE, false);
            ObjectSetInteger(0, nm, OBJPROP_HIDDEN, true);
            cs++;
         }
      }
   }
}

//+------------------------------------------------------------------+
//| OPERACIONES VISUALES: registro, calculo, seguimiento y dibujo    |
//+------------------------------------------------------------------+
int BestTP(const STrade &t)
{
   int b = 0;
   for(int k = 0; k < 4; k++) if(t.tpHit[k]) b = k + 1;
   return b;
}

//--- 1) DETECCION + 2) CALCULO (niveles fijos al cierre de la vela de señal)
void AddTrade(int dir, int i, string tag,
              const datetime &time[], const double &high[], const double &low[], const double &close[],
              double atr, double sh, double slw, int ish, int isl)
{
   int n = ArraySize(g_tr);
   ArrayResize(g_tr, n + 1);

   double entry = close[i];

   // SL por estructura: extremo de la vela o ultimo swing opuesto + colchon ATR
   double struc;
   if(dir == 1) { struc = low[i];  if(isl >= 0 && slw < entry) struc = MathMin(struc, slw); }
   else         { struc = high[i]; if(ish >= 0 && sh  > entry) struc = MathMax(struc, sh);  }
   double risk = MathAbs(entry - struc) + atr * InpSLBuffer;
   risk = MathMax(risk, atr * InpSLMinAtr);
   risk = MathMin(risk, atr * InpSLMaxAtr);

   // Tramo Fibonacci: ultimo tramo de estructura (swing high - swing low), limitado por ATR
   double leg = atr * 3.0;
   if(ish >= 0 && isl >= 0 && sh > slw) leg = sh - slw;
   leg = MathMax(leg, atr * InpLegMinAtr);
   leg = MathMin(leg, atr * InpLegMaxAtr);

   double fib[4];
   fib[0] = InpFib1; fib[1] = InpFib2; fib[2] = InpFib3; fib[3] = InpFib4;

   g_tr[n].dir = dir;
   g_tr[n].bar = i;
   g_tr[n].t0  = time[i];
   g_tr[n].tag = tag;
   g_tr[n].entry = entry;
   g_tr[n].sl    = entry - dir * risk;
   for(int k = 0; k < 4; k++)
   {
      g_tr[n].tp[k]     = entry + dir * leg * fib[k];
      g_tr[n].tpHit[k]  = false;
      g_tr[n].tpTime[k] = 0;
   }
   g_tr[n].slHit = false; g_tr[n].slTime = 0;
   g_tr[n].protHit = false; g_tr[n].slNow = g_tr[n].sl;
   g_tr[n].retrace = false;
   g_tr[n].maxFav = 0; g_tr[n].maxAdv = 0;
   g_tr[n].finished = false; g_tr[n].tEnd = 0;
   g_tr[n].result = 0;
}

//--- 4) SEGUIMIENTO: recorre las velas posteriores a la señal (incluye la vela en formacion)
//    Si en una misma vela toca SL y TP se asume SL primero (criterio conservador).
void EvalTrade(STrade &t, int total, const datetime &time[], const double &high[], const double &low[])
{
   t.slHit = false; t.slTime = 0; t.retrace = false;
   t.protHit = false; t.slNow = t.sl;
   t.maxFav = 0; t.maxAdv = 0; t.finished = false; t.tEnd = 0;
   for(int k = 0; k < 4; k++) { t.tpHit[k] = false; t.tpTime[k] = 0; }

   int d = t.dir;
   for(int j = t.bar + 1; j < total; j++)
   {
      double fav = (d == 1) ? high[j] : low[j];   // extremo a favor
      double adv = (d == 1) ? low[j]  : high[j];  // extremo en contra

      // SL vigente: con InpTrail, al tocar TPk (k >= InpTrailStart) el SL sube al TP(k-1) (o a la entrada si k = 1).
      // Se usa lo alcanzado en velas ANTERIORES (criterio conservador, igual que antes).
      double slEff = t.sl;
      bool   trailed = false;
      if(InpTrail)
         for(int k = 3; k >= 0; k--)
            if(t.tpHit[k] && k + 1 >= InpTrailStart)
            { slEff = (k == 0 ? t.entry : t.tp[k - 1]); trailed = true; break; }
      t.slNow = slEff;

      if(d * (slEff - adv) >= 0)                  // SL tocado
      {
         if(trailed) t.protHit = true; else t.slHit = true;
         t.slTime = time[j];
         t.finished = true; t.tEnd = time[j];
         t.maxAdv = MathMax(t.maxAdv, d * (t.entry - adv));
         break;
      }

      bool hadTP1 = t.tpHit[0];
      for(int k = 0; k < 4; k++)
         if(!t.tpHit[k] && d * (fav - t.tp[k]) >= 0)
         { t.tpHit[k] = true; t.tpTime[k] = time[j]; }

      t.maxFav = MathMax(t.maxFav, d * (fav - t.entry));
      t.maxAdv = MathMax(t.maxAdv, d * (t.entry - adv));
      if(hadTP1 && d * (t.entry - adv) >= 0) t.retrace = true;   // volvio a la entrada tras TP1

      if(t.tpHit[3]) { t.finished = true; t.tEnd = time[j]; break; }
      if(j - t.bar >= InpTradeMaxBars) { t.finished = true; t.tEnd = time[j]; break; }
   }

   int best = BestTP(t);
   if(!t.finished)  t.result = 0;
   else if(t.protHit) t.result = -3;
   else if(t.slHit) t.result = -1;
   else             t.result = (best > 0) ? best : -2;
}

string ResultText(const STrade &t)
{
   int best = BestTP(t);
   if(t.result == 0)  return (best > 0 ? StringFormat("EN CURSO (TP%d alcanzado)", best) : "EN CURSO");
   if(t.result > 0)   return StringFormat("TP%d ALCANZADO", t.result);
   if(t.result == -1) return (best > 0 ? StringFormat("SL (despues de TP%d)", best) : "SL");
   if(t.result == -3) return StringFormat("SL PROTEGIDO (despues de TP%d)", best);
   return "SIN OBJETIVO";
}

//--- helpers de dibujo (crean o actualizan)
void TLine(string name, datetime t1, datetime t2, double price, color clr, ENUM_LINE_STYLE st, int w)
{
   if(ObjectFind(0, name) < 0)
   {
      ObjectCreate(0, name, OBJ_TREND, 0, t1, price, t2, price);
      ObjectSetInteger(0, name, OBJPROP_RAY_RIGHT, false);
      ObjectSetInteger(0, name, OBJPROP_SELECTABLE, false);
      ObjectSetInteger(0, name, OBJPROP_HIDDEN, true);
   }
   else
   {
      ObjectMove(0, name, 0, t1, price);
      ObjectMove(0, name, 1, t2, price);
   }
   ObjectSetInteger(0, name, OBJPROP_COLOR, clr);
   ObjectSetInteger(0, name, OBJPROP_STYLE, st);
   ObjectSetInteger(0, name, OBJPROP_WIDTH, w);
}

void TRect(string name, datetime t1, double p1, datetime t2, double p2, color clr, bool fill)
{
   if(ObjectFind(0, name) < 0)
   {
      ObjectCreate(0, name, OBJ_RECTANGLE, 0, t1, p1, t2, p2);
      ObjectSetInteger(0, name, OBJPROP_SELECTABLE, false);
      ObjectSetInteger(0, name, OBJPROP_HIDDEN, true);
   }
   else
   {
      ObjectMove(0, name, 0, t1, p1);
      ObjectMove(0, name, 1, t2, p2);
   }
   ObjectSetInteger(0, name, OBJPROP_COLOR, clr);
   ObjectSetInteger(0, name, OBJPROP_FILL, fill);
   ObjectSetInteger(0, name, OBJPROP_BACK, fill);
}

void TText(string name, datetime t, double price, string txt, color clr)
{
   if(ObjectFind(0, name) < 0)
   {
      ObjectCreate(0, name, OBJ_TEXT, 0, t, price);
      ObjectSetInteger(0, name, OBJPROP_FONTSIZE, 8);
      ObjectSetInteger(0, name, OBJPROP_ANCHOR, ANCHOR_LEFT);
      ObjectSetInteger(0, name, OBJPROP_SELECTABLE, false);
      ObjectSetInteger(0, name, OBJPROP_HIDDEN, true);
   }
   else ObjectMove(0, name, 0, t, price);
   ObjectSetString(0, name, OBJPROP_TEXT, txt);
   ObjectSetInteger(0, name, OBJPROP_COLOR, clr);
}

string DistTxt(double v, double cur)
{
   return "$" + DoubleToString(v, 2);
}

//--- 3) RECUADRO DINAMICO
//    Completo solo para la ultima operacion abierta; el resto va compacto (lineas finas)
void DrawTrade(const STrade &t, double cur, datetime tNow, bool latest)
{
   string id  = PFX2 + IntegerToString(t.bar) + "_";
   bool   fin = t.finished;
   bool   full = (latest && !fin);
   int    d   = t.dir;
   datetime te = fin ? t.tEnd : (datetime)(tNow + (long)PeriodSeconds(_Period) * InpExtendBars);
   color cMain = fin ? InpColDone : (d == 1 ? InpColBuy : InpColSell);

   if(!full) ObjectsDeleteAll(0, id);   // limpia restos del modo completo

   string et = StringFormat("%s %s @ %s  ->  %s", (d == 1 ? "COMPRA" : "VENTA"), t.tag,
                            DoubleToString(t.entry, _Digits), ResultText(t));
   if(t.retrace) et += " | retroceso a entrada";

   if(!full)
   {
      TLine(id + "ENT", t.t0, te, t.entry, cMain, STYLE_SOLID, 1);
      TText(id + "ENTT", te, t.entry, " " + et, cMain);
      TLine(id + "SL", t.t0, te, t.slNow, InpColDone, STYLE_DOT, 1);
      for(int k = 0; k < 4; k++)
      {
         string nm = "TP" + IntegerToString(k + 1);
         TLine(id + nm, t.t0, te, t.tp[k], cMain, (t.tpHit[k] ? STYLE_SOLID : STYLE_DOT), 1);
         if(t.tpHit[k]) TText(id + nm + "T", te, t.tp[k], " " + nm + " ✔", cMain);
      }
      if(t.slHit || t.protHit) TText(id + "SLT", te, t.slNow, (t.protHit ? " SL protegido ✔" : " SL ✖"), InpColDone);
      return;
   }

   // --- COMPLETO: recuadro de riesgo (entrada -> SL) y zona objetivo (entrada -> TP4), solo contorno
   TRect(id + "RSK", t.t0, t.entry, te, t.sl, (InpFillBoxes ? (d == 1 ? C'20,55,30' : C'80,28,28') : clrTomato), InpFillBoxes);
   TRect(id + "RWD", t.t0, t.entry, te, t.tp[3], cMain, false);

   // linea de maximo avance logrado
   if(t.maxFav > 0)
   {
      double prog = t.entry + d * MathMin(t.maxFav, MathAbs(t.tp[3] - t.entry));
      TLine(id + "PRG", t.t0, te, prog, clrGold, STYLE_DOT, 1);
      TText(id + "PRGT", t.t0, prog, "max avance ", clrGold);
   }

   TLine(id + "ENT", t.t0, te, t.entry, cMain, STYLE_SOLID, 2);
   TText(id + "ENTT", te, t.entry, " " + et, cMain);

   double rs = MathMax(0.0, d * (cur - t.slNow));
   string slTag = (t.slNow != t.sl) ? " (movido)" : "";
   TLine(id + "SL", t.t0, te, t.slNow, clrTomato, STYLE_SOLID, 2);
   TText(id + "SLT", te, t.slNow, " SL " + DoubleToString(t.slNow, _Digits) + slTag + " | falta " + DistTxt(rs, cur), clrTomato);

   for(int k = 0; k < 4; k++)
   {
      string nm = "TP" + IntegerToString(k + 1);
      TLine(id + nm, t.t0, te, t.tp[k], cMain, (t.tpHit[k] ? STYLE_SOLID : STYLE_DASH), (t.tpHit[k] ? 3 : 2));
      string tx = nm + " " + DoubleToString(t.tp[k], _Digits);
      if(t.tpHit[k]) tx += "  ✔";
      else           tx += " | faltan " + DistTxt(MathMax(0.0, d * (t.tp[k] - cur)), cur);
      TText(id + nm + "T", te, t.tp[k], " " + tx, cMain);
   }
}

//--- Reconstruye el historial completo (determinista: niveles fijos) y lo dibuja
void RebuildTrades(int total, const datetime &time[], const double &high[], const double &low[], const double &close[])
{
   ObjectsDeleteAll(0, PFX2);
   int n = ArraySize(g_tr);
   g_stTP = 0; g_stSL = 0; g_stProt = 0; g_stNone = 0; g_stOpen = 0;
   for(int k = 0; k < n; k++)
   {
      EvalTrade(g_tr[k], total, time, high, low);
      if(g_tr[k].result > 0)        g_stTP++;
      else if(g_tr[k].result == -1) g_stSL++;
      else if(g_tr[k].result == -3) g_stProt++;
      else if(g_tr[k].result == -2) g_stNone++;
      else                          g_stOpen++;
   }
   double cur = close[total - 1];
   for(int k = MathMax(0, n - InpMaxTradesShown); k < n; k++)
      DrawTrade(g_tr[k], cur, time[total - 1], (k == n - 1));
}

//--- En cada tick: solo se actualizan las operaciones abiertas
void UpdateLiveTrades(int total, const datetime &time[], const double &high[], const double &low[], const double &close[])
{
   int n = ArraySize(g_tr);
   if(n == 0) return;
   double cur = close[total - 1];
   bool any = false;
   for(int k = MathMax(0, n - InpMaxTradesShown); k < n; k++)
   {
      if(g_tr[k].finished) continue;
      EvalTrade(g_tr[k], total, time, high, low);
      DrawTrade(g_tr[k], cur, time[total - 1], (k == n - 1));
      any = true;
   }
   if(any) ChartRedraw();
}

//+------------------------------------------------------------------+
int OnCalculate(const int rates_total,
                const int prev_calculated,
                const datetime &time[],
                const double &open[],
                const double &high[],
                const double &low[],
                const double &close[],
                const long &tick_volume[],
                const long &volume[],
                const int &spread[])
{
   if(rates_total < InpSwing * 2 + 30) return 0;

   //--- EMAs y ATR (se actualizan en cada tick)
   int start = (prev_calculated > 1) ? prev_calculated - 1 : 0;
   double a1 = 2.0 / (InpEma1 + 1), a2 = 2.0 / (InpEma2 + 1), a3 = 2.0 / (InpEma3 + 1);
   for(int i = start; i < rates_total; i++)
   {
      if(i == 0)
      {
         bEma1[0] = close[0]; bEma2[0] = close[0]; bEma3[0] = close[0];
         bAtr[0]  = high[0] - low[0];
         bBuy[0] = 0; bSell[0] = 0;
         continue;
      }
      bEma1[i] = a1 * close[i] + (1 - a1) * bEma1[i - 1];
      bEma2[i] = a2 * close[i] + (1 - a2) * bEma2[i - 1];
      bEma3[i] = a3 * close[i] + (1 - a3) * bEma3[i - 1];
      double tr = MathMax(high[i], close[i - 1]) - MathMin(low[i], close[i - 1]);
      bAtr[i] = (bAtr[i - 1] * (InpAtrPeriod - 1) + tr) / InpAtrPeriod;
   }

   //--- Estructura y señales: solo al abrir vela nueva (usa velas cerradas)
   bool newBar = (prev_calculated == 0 || time[rates_total - 1] != g_lastBar);
   if(!newBar)
   {
      if(InpShowTrades) UpdateLiveTrades(rates_total, time, high, low, close);
      return rates_total;
   }
   g_lastBar = time[rates_total - 1];

   for(int i = 0; i < rates_total; i++) { bBuy[i] = 0; bSell[i] = 0; }
   ObjectsDeleteAll(0, PFX);
   ArrayResize(g_tr, 0);

   int first = MathMax(InpSwing * 2 + 1, rates_total - InpMaxBars);

   double lastSH = 0, lastSL = 0;
   int    idxSH = -1, idxSL = -1;
   bool   usedSH = true, usedSL = true;
   int    trend  = 0;   // estructura: 1 alcista, -1 bajista, 0 sin definir

   for(int i = first; i <= rates_total - 2; i++)
   {
      //--- confirmar pivotes (se conocen InpSwing velas despues)
      int p = i - InpSwing;
      if(p >= InpSwing)
      {
         if(IsPivotHigh(high, p, InpSwing)) { lastSH = high[p]; idxSH = p; usedSH = false; }
         if(IsPivotLow(low, p, InpSwing))   { lastSL = low[p];  idxSL = p; usedSL = false; }
      }

      int sig = 0;
      string tag = "";

      bool swLow  = (idxSL >= 0 && !usedSL && low[i]  < lastSL && close[i] > lastSL);
      bool swHigh = (idxSH >= 0 && !usedSH && high[i] > lastSH && close[i] < lastSH);
      bool bosUp  = (idxSH >= 0 && !usedSH && close[i] > lastSH);
      bool bosDn  = (idxSL >= 0 && !usedSL && close[i] < lastSL);

      //--- Sweeps (barrido de liquidez)
      if(swLow && (!swHigh || close[i] >= open[i]))
      {
         sig = 1; tag = "SWEEP";
         if(InpShowSweeps)
         {
            string id = IntegerToString(i);
            DrawLevel(PFX + "SWL_" + id, time[idxSL], time[i], lastSL, clrAqua, STYLE_DOT, 1);
            DrawText(PFX + "SWT_" + id, time[i], low[i], "SWP", clrAqua, ANCHOR_UPPER);
         }
         usedSL = true;
      }
      else if(swHigh)
      {
         sig = -1; tag = "SWEEP";
         if(InpShowSweeps)
         {
            string id = IntegerToString(i);
            DrawLevel(PFX + "SWL_" + id, time[idxSH], time[i], lastSH, clrAqua, STYLE_DOT, 1);
            DrawText(PFX + "SWT_" + id, time[i], high[i], "SWP", clrAqua, ANCHOR_LOWER);
         }
         usedSH = true;
      }

      //--- BOS (continuacion) / CHoCH (cambio de estructura)
      //    Rompe maximo con tendencia previa bajista => CHoCH alcista
      //    Rompe maximo con tendencia previa alcista o sin definir => BOS alcista
      if(bosUp)
      {
         bool choch = (trend == -1);
         string lbl = choch ? "CHoCH" : "BOS";
         if(InpShowBOS)
         {
            color  c  = choch ? clrGold : clrDodgerBlue;
            string id = IntegerToString(i);
            DrawLevel(PFX + "BOU_" + id, time[idxSH], time[i], lastSH, c,
                      choch ? STYLE_DASH : STYLE_SOLID, choch ? 2 : 1);
            DrawText(PFX + "BOT_" + id, time[i], lastSH, lbl, c, ANCHOR_LOWER);
         }
         if(sig == 0 && (choch ? InpSignalCHoCH : InpSignalBOS)) { sig = 1; tag = lbl; }
         trend  = 1;
         usedSH = true;
      }
      else if(bosDn)
      {
         bool choch = (trend == 1);
         string lbl = choch ? "CHoCH" : "BOS";
         if(InpShowBOS)
         {
            color  c  = choch ? clrViolet : clrOrangeRed;
            string id = IntegerToString(i);
            DrawLevel(PFX + "BOD_" + id, time[idxSL], time[i], lastSL, c,
                      choch ? STYLE_DASH : STYLE_SOLID, choch ? 2 : 1);
            DrawText(PFX + "BOT_" + id, time[i], lastSL, lbl, c, ANCHOR_UPPER);
         }
         if(sig == 0 && (choch ? InpSignalCHoCH : InpSignalBOS)) { sig = -1; tag = lbl; }
         trend  = -1;
         usedSL = true;
      }

      //--- Filtros XAU: horario, hueco de mercado y spread
      if(sig != 0)
      {
         MqlDateTime dt; TimeToStruct(time[i], dt);
         if(InpUseSession && (dt.hour < InpSessStart || dt.hour >= InpSessEnd)) sig = 0;
         if(InpSkipGap && i > 0 && (time[i] - time[i - 1]) > (datetime)(PeriodSeconds(_Period) * 3)) sig = 0;
         if(InpMaxSpread > 0 && spread[i] > InpMaxSpread) sig = 0;
      }

      //--- Flechas (las EMA NO filtran: son solo informativas)
      double arrowPx = 0;
      if(sig == 1)  arrowPx = low[i]  - bAtr[i] * 0.5;
      if(sig == -1) arrowPx = high[i] + bAtr[i] * 0.5;
      if(InpShowArrows)
      {
         if(sig == 1)  bBuy[i]  = arrowPx;
         if(sig == -1) bSell[i] = arrowPx;
      }
      if(sig != 0 && InpShowTrades)
         AddTrade(sig, i, tag, time, high, low, close, bAtr[i], lastSH, lastSL, idxSH, idxSL);
      if(sig != 0 && InpShowTags && InpShowArrows)
         DrawText(PFX + "TAG_" + IntegerToString(i), time[i],
                  (sig == 1 ? arrowPx - bAtr[i] * 0.4 : arrowPx + bAtr[i] * 0.4),
                  tag, (sig == 1 ? clrLime : clrRed),
                  (sig == 1 ? ANCHOR_UPPER : ANCHOR_LOWER));

      //--- Alertas: solo ultima vela cerrada y reciente
      if(i == rates_total - 2 && sig != 0 && time[i] != g_lastAlert &&
         (TimeCurrent() - time[i]) < 2 * PeriodSeconds(_Period))
      {
         g_lastAlert = time[i];
         bool emaOk = (sig == 1) ? (bEma1[i] > bEma2[i] && bEma2[i] > bEma3[i])
                                 : (bEma1[i] < bEma2[i] && bEma2[i] < bEma3[i]);
         string msg = StringFormat("%s %s: %s (%s) @ %s | %s",
                                   _Symbol, TFName(_Period),
                                   (sig == 1 ? "COMPRA" : "VENTA"), tag,
                                   DoubleToString(close[i], _Digits),
                                   (emaOk ? "EMAs a favor" : "EMAs sin alinear"));
         if(InpAlertPopup) Alert(msg);
         if(InpAlertPush)  SendNotification(msg);
         if(InpAlertSound) PlaySound("alert.wav");
      }
   }

   //--- Operaciones: seguimiento + dibujo
   if(InpShowTrades) RebuildTrades(rates_total, time, high, low, close);

   //--- Zonas y panel
   if(InpShowZones) DrawZones(time[rates_total - 1]);
   if(InpShowPanel)
   {
      PanelLine(0, PERIOD_H4);
      PanelLine(1, PERIOD_H1);
      PanelLine(2, PERIOD_M15);
      PanelLine(3, PERIOD_M5);

      string st = "sin definir"; color sc = clrSilver;
      if(trend == 1)       { st = "ALCISTA"; sc = clrLime; }
      else if(trend == -1) { st = "BAJISTA"; sc = clrRed; }
      PanelText(4, "Estructura " + TFName(_Period) + ": " + st, sc);

      int k = rates_total - 2;
      string et = "EMAs mixtas"; color ec = clrGold;
      if(bEma1[k] > bEma2[k] && bEma2[k] > bEma3[k])      { et = "EMAs alcistas"; ec = clrLime; }
      else if(bEma1[k] < bEma2[k] && bEma2[k] < bEma3[k]) { et = "EMAs bajistas"; ec = clrRed; }
      PanelText(5, et + " (informativo)", ec);
      if(InpShowTrades)
         PanelText(6, (InpTrail
                       ? StringFormat("Operaciones: TP %d | SL %d | protegidas %d | sin obj. %d | abiertas %d",
                                      g_stTP, g_stSL, g_stProt, g_stNone, g_stOpen)
                       : StringFormat("Operaciones: TP %d | SL %d | sin obj. %d | abiertas %d",
                                      g_stTP, g_stSL, g_stNone, g_stOpen)), clrSilver);
   }
   ChartRedraw();
   return rates_total;
}
//+------------------------------------------------------------------+
