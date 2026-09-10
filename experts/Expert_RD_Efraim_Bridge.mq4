#property copyright "Copyright 2026, GC Softwares"
#property link      "https://gcsoftwares.com"
#property version   "1.03"
#property strict

//+------------------------------------------------------------------+
//| Expert_RD_Efraim_Bridge.mq4                                      |
//| Confluencia: seta + bolinha R/D (mesmo candle)                   |
//| Opcional 3a: proxima vela corrige 50% do candle da bolinha       |
//| Protocolo HTTP compatível com Expert_BollingerCandles_Bridge     |
//+------------------------------------------------------------------+

input group "Conexao e Painel"
input string InpUrlApi = "https://gcsoftwares.com/api/signals";
input string InpTokenBearer = "wcClv0vHJmGSXTuDBJOAJXMj7EKg0lDP9kVwKzu9KUAGp4o3IyjBGhXjWgGG66oC";
input string InpIdRobo = "demo";
input string InpFonteSinal = "rd_efraim";
input bool   InpLogsDetalhados = true;
input bool   InpLogsVerbosos = false;
input bool   InpEnviarResultadoNuvem = true;

input group "Estrategia RD (MA Diff + Signal)"
input int                InpMaFastPeriod = 1;
input int                InpMaSlowPeriod = 34;
input int                InpSignalPeriod = 5;
input ENUM_APPLIED_PRICE InpMaPrice = PRICE_CLOSE;
input bool               InpInvertSignal = false;
input int                InpToleranciaResultadoPontos = 0;
input int                InpPreCloseSegundos = 0; // 0 = so no fechamento da vela

input group "Entrada Inteligente"
input bool   InpEntradaInteligentePadrao = false; // false = EXECUTE direto | true = ARM+EXECUTE
input double InpEntradaInteligentePips = 2.0;
input int    InpEntradaInteligenteMaxWaitSeg = 0; // 0 = ate o fim da vela

input group "3a Confluencia - Correcao 50%"
input bool   InpCorrecao50Padrao = true; // ativado por padrao | botao na UI liga/desliga
input double InpPctCorrecao = 50.0; // % da amplitude (H-L) do candle da bolinha

input group "Alertas e Visual"
input bool   InpAlertaPopup = true;
input bool   InpAlertaSonoro = true;
input string InpArquivoSom = "alert.wav";
input bool   InpDesenharSetas = true;
input bool   InpDesenharBolinhaRD = true;
input bool   InpDesenharSemConfluencia = true; // mostra seta/bolinha even sem match; so o placar exige os dois
input color  InpCorCall = clrYellow;
input color  InpCorPut = clrDodgerBlue;
input color  InpCorBolinhaR = C'73,205,132';   // #49cd84
input color  InpCorBolinhaD = C'228,108,172';  // #e46cac
input int    InpCodigoSetaCall = 233;
input int    InpCodigoSetaPut = 234;
input int    InpCodigoBolinha = 159;
input int    InpOffsetSetaPontos = 15;
input int    InpOffsetBolinhaPontos = 28;
input bool   InpExibirUi = true;
input int    InpUiX = 10;
input int    InpUiY = 20;
input bool   InpBackfillAoIniciar = true;
input int    InpCandlesBackfill = 1500;

#define RD_UI_PREFIX "RD_EFRAIM_"
#define RD_ARROW_PREFIX "RD_ARW_"
#define RD_DOT_PREFIX "RD_DOT_"
#define RD_RDTXT_PREFIX "RD_RDT_"
#define RD_LABEL_PREFIX "RD_LBL_"
#define RD_BTN_SMART "RD_EFRAIM_BTN_SMART"
#define RD_BTN_PAUSE "RD_EFRAIM_BTN_PAUSE"
#define RD_BTN_FIB50 "RD_EFRAIM_BTN_FIB50"
#define RD_PANEL_BG "RD_EFRAIM_PANEL_BG"
#define RD_PANEL_TITLE "RD_EFRAIM_TITLE"
#define RD_PANEL_SCORE "RD_EFRAIM_SCORE"
#define RD_PANEL_ACC "RD_EFRAIM_ACC"
#define RD_PANEL_STATUS "RD_EFRAIM_STATUS"
#define RD_PANEL_MODE "RD_EFRAIM_MODE"
#define RD_PANEL_CONF "RD_EFRAIM_CONF"
#define RD_FIB_LINE_PREFIX "RD_FIB50_"

datetime g_lastClosedBarTime = 0;
datetime g_lastSignalBarTime = 0;
bool     g_paused = false;
bool     g_smartEntryEnabled = false;
bool     g_fib50Enabled = true;

int      g_wins = 0;
int      g_losses = 0;
int      g_draws = 0;
int      g_signalsSent = 0;
int      g_arrowsSeen = 0;
int      g_rdSeen = 0;
int      g_pairConfluence = 0;   // seta + R/D
int      g_confluenceCount = 0;  // entradas validas (com 50% se ativo)
int      g_fib50Miss = 0;

// Resultado pendente (1 vela)
bool     g_pendingActive = false;
bool     g_pendingIsCall = false;
double   g_pendingEntryPrice = 0.0;
datetime g_pendingEntryBarTime = 0;
datetime g_pendingSignalTs = 0;
string   g_pendingSignalKey = "";
string   g_pendingTf = "";
string   g_pendingFonte = "";
bool     g_pendingIgnorePlacar = false; // apos recalculo do filtro, nao mistura resultado live antigo no placar

// ARM / entrada inteligente
bool     g_smartActive = false;
bool     g_smartIsCall = false;
double   g_smartCandleOpen = 0.0;
double   g_smartTarget = 0.0;
datetime g_smartDeadline = 0;
datetime g_smartSignalTs = 0;
string   g_smartSignalKey = "";
string   g_smartTf = "";
string   g_smartFonte = "";
datetime g_smartPendingEntryBarTime = 0;

// 3a confluencia: aguarda correcao X% na vela de entrada
bool     g_fib50Active = false;
bool     g_fib50IsCall = false;
double   g_fib50Level = 0.0;
double   g_fib50SignalHigh = 0.0;
double   g_fib50SignalLow = 0.0;
datetime g_fib50SignalBarTime = 0;
datetime g_fib50EntryBarTime = 0;
datetime g_fib50SignalTs = 0;
string   g_fib50SignalKey = "";
string   g_fib50Tf = "";
string   g_fib50Fonte = "";
string   g_fib50Dir = "";

// Forward declarations
void _ClearFib50Pending(bool sendCancel, string reason);
void _ArmPendingResult(bool isCall, double entryPrice, datetime entryBarTime, datetime signalTs, string signalKey, string tf, string fonte);
bool _SendCloudTrade(string direction, string timeframe, datetime signalTs, string signalKey,
                     string action, double candleOpen, double triggerPrice, double targetPrice, string cancelReason);
void _NotifySignal(string symbol, string direction, string timeframe);
void _DrawArrow(datetime t, string dir, double price);
void _DrawRdMarker(datetime t, string dir, double price);
void _DrawResultLabel(datetime t, string res, string dir);
void _SendExecute(string dir, datetime signalTs, string signalKey, string tf, string fonte, double entryPrice);
void _ArmSmartEntry(bool isCall, double candleOpen, datetime entryBarTime, datetime signalTs, string signalKey, string tf, string fonte);
void _CancelSmartPending(string reason);
void _ClearSmartPending();
string _ResolveOutcome(string dir, double entry, double closePx);
void _ApplyScore(string res, bool countSignal);
string _NormalizeDirection(string direction);
string _ResolveFonte(string fonteOverride);
string _GetTf();
string _BuildSignalKey(string symbol, string direction, string timeframe, datetime signalTs);

//+------------------------------------------------------------------+
int OnInit()
{
   g_smartEntryEnabled = InpEntradaInteligentePadrao;
   g_fib50Enabled = InpCorrecao50Padrao;
   g_lastClosedBarTime = iTime(NULL, 0, 0);

   if(InpBackfillAoIniciar)
      _BackfillHistory();

   if(InpExibirUi)
      _BuildUi();

   _RefreshUi();
   EventSetTimer(1);

   Print("EA RD Efraim Bridge iniciado. fonte=", _ResolveFonte(""),
         " tf=", _GetTf(),
         " smart=", (g_smartEntryEnabled ? "on" : "off"),
         " fib50=", (g_fib50Enabled ? "on" : "off"),
         " fast=", InpMaFastPeriod, " slow=", InpMaSlowPeriod, " sig=", InpSignalPeriod);
   return(INIT_SUCCEEDED);
}

void OnDeinit(const int reason)
{
   EventKillTimer();
   _ClearSmartPending();
   _ClearFib50Pending(false, "");
   ObjectsDeleteAll(0, RD_UI_PREFIX);
   Comment("");
}

void OnTimer()
{
   _ProcessFib50Pending();
   _ProcessSmartPending();
   if(InpPreCloseSegundos > 0)
      _TryPreCloseSignal();
   _RefreshUi();
}

void OnTick()
{
   _ProcessFib50Pending();
   _ProcessSmartPending();
   _ProcessPendingResult();

   datetime barTime = iTime(NULL, 0, 0);
   if(barTime <= 0) return;

   if(barTime != g_lastClosedBarTime)
   {
      g_lastClosedBarTime = barTime;
      // Nova vela: avaliar cruzamento no candle que acabou de fechar (shift 1)
      _EvaluateClosedBarSignal(1, true);
   }

   _RefreshUi();
}

void OnChartEvent(const int id, const long &lparam, const double &dparam, const string &sparam)
{
   if(id != CHARTEVENT_OBJECT_CLICK) return;

   if(sparam == RD_BTN_SMART)
   {
      g_smartEntryEnabled = !g_smartEntryEnabled;
      if(!g_smartEntryEnabled && g_smartActive)
         _CancelSmartPending("smart_mode_off");
      ObjectSetInteger(0, RD_BTN_SMART, OBJPROP_STATE, false);
      _RefreshUi();
      ChartRedraw(0);
      return;
   }

   if(sparam == RD_BTN_FIB50)
   {
      g_fib50Enabled = !g_fib50Enabled;
      if(!g_fib50Enabled && g_fib50Active)
         _ClearFib50Pending(true, "fib50_mode_off");
      // Recalcula placar/acertividade obedecendo o filtro atual (50% on/off)
      _BackfillHistory();
      if(g_pendingActive)
         g_pendingIgnorePlacar = true; // placar fica so o do historico com o filtro atual
      ObjectSetInteger(0, RD_BTN_FIB50, OBJPROP_STATE, false);
      _RefreshUi();
      ChartRedraw(0);
      if(InpLogsDetalhados)
         Print("Placar recalculado com filtro 50%=", (g_fib50Enabled ? "ON" : "OFF"),
               " W/L/D=", g_wins, "/", g_losses, "/", g_draws,
               " OK=", g_confluenceCount, " Miss50=", g_fib50Miss);
      return;
   }

   if(sparam == RD_BTN_PAUSE)
   {
      g_paused = !g_paused;
      ObjectSetInteger(0, RD_BTN_PAUSE, OBJPROP_STATE, false);
      _RefreshUi();
      ChartRedraw(0);
      return;
   }
}

//+------------------------------------------------------------------+
//| Estrategia                                                        |
//+------------------------------------------------------------------+
double _SmaPrice(int period, int shift)
{
   if(period <= 1)
      return(iMA(NULL, 0, 1, 0, MODE_SMA, InpMaPrice, shift));
   return(iMA(NULL, 0, period, 0, MODE_SMA, InpMaPrice, shift));
}

double _Buffer1(int shift)
{
   return(_SmaPrice(InpMaFastPeriod, shift) - _SmaPrice(InpMaSlowPeriod, shift));
}

double _WmaBuffer1(int period, int shift)
{
   if(period <= 1) return(_Buffer1(shift));
   double sum = 0.0;
   double wsum = 0.0;
   for(int i = 0; i < period; i++)
   {
      double w = (double)(period - i);
      sum += _Buffer1(shift + i) * w;
      wsum += w;
   }
   if(wsum <= 0.0) return(0.0);
   return(sum / wsum);
}

// CALL: buffer1 cruza acima do signal | PUT: cruza abaixo
int _MaCrossAtShift(int shift)
{
   int need = MathMax(InpMaSlowPeriod, InpSignalPeriod) + 5;
   if(Bars <= need + shift) return(0);

   double b1_0 = _Buffer1(shift);
   double b2_0 = _WmaBuffer1(InpSignalPeriod, shift);
   double b1_1 = _Buffer1(shift + 1);
   double b2_1 = _WmaBuffer1(InpSignalPeriod, shift + 1);

   bool buy = (b1_0 > b2_0 && b1_1 < b2_1);
   bool sell = (b1_0 < b2_0 && b1_1 > b2_1);

   if(buy && !sell) return(1);
   if(sell && !buy) return(-1);
   return(0);
}

// Bolinha R / D (mesmo candle / chart TF — como no script original)
// R: prev vermelho, atual verde e fecha acima da maxima anterior
// D: prev verde, atual vermelho e fecha abaixo da minima anterior
int _RdConfirmAtShift(int shift)
{
   if(Bars <= shift + 2) return(0);

   double o0 = iOpen(NULL, 0, shift);
   double c0 = iClose(NULL, 0, shift);
   double o1 = iOpen(NULL, 0, shift + 1);
   double c1 = iClose(NULL, 0, shift + 1);
   double h1 = iHigh(NULL, 0, shift + 1);
   double l1 = iLow(NULL, 0, shift + 1);

   bool bullR = (c1 < o1) && (c0 > o0) && (c0 > h1);
   bool bearD = (c1 > o1) && (c0 < o0) && (c0 < l1);

   if(bullR && !bearD) return(1);
   if(bearD && !bullR) return(-1);
   return(0);
}

string _DirFromSignal(int sig)
{
   if(sig > 0) return(InpInvertSignal ? "put" : "call");
   if(sig < 0) return(InpInvertSignal ? "call" : "put");
   return("");
}

bool _HasConfluence(string dir, int rd)
{
   string d = _NormalizeDirection(dir);
   if(d == "call") return(rd == 1);
   if(d == "put") return(rd == -1);
   return(false);
}

double _FibPct()
{
   double pct = InpPctCorrecao;
   if(pct < 1.0) pct = 1.0;
   if(pct > 100.0) pct = 100.0;
   return(pct / 100.0);
}

// Nivel de correcao no candle da bolinha (ex.: 50% da amplitude H-L)
double _CorrectionLevelOfBar(int shift)
{
   double hi = iHigh(NULL, 0, shift);
   double lo = iLow(NULL, 0, shift);
   return(lo + (hi - lo) * _FibPct());
}

double _CorrectionLevelHL(double hi, double lo)
{
   return(lo + (hi - lo) * _FibPct());
}

// CALL: correcao = puxa ate o nivel (Low do entry <= nivel)
// PUT:  correcao = sobe ate o nivel (High do entry >= nivel)
bool _BarTouchedCorrection(bool isCall, double level, double barHigh, double barLow)
{
   if(level <= 0.0) return(false);
   if(isCall) return(barLow <= level);
   return(barHigh >= level);
}

bool _LiveTouchedCorrection(bool isCall, double level)
{
   if(level <= 0.0) return(false);
   double bid = Bid;
   if(bid <= 0.0) bid = Close[0];
   if(isCall)
      return(Low[0] <= level || bid <= level);
   return(High[0] >= level || bid >= level);
}

void _DrawFib50Level(datetime signalTime, datetime entryTime, double level, bool isCall)
{
   string name = RD_FIB_LINE_PREFIX + IntegerToString((int)signalTime);
   if(ObjectFind(0, name) >= 0) ObjectDelete(0, name);
   datetime t2 = entryTime + PeriodSeconds();
   if(t2 <= entryTime) t2 = entryTime + PeriodSeconds();
   ObjectCreate(0, name, OBJ_TREND, 0, signalTime, level, t2, level);
   ObjectSetInteger(0, name, OBJPROP_COLOR, isCall ? InpCorBolinhaR : InpCorBolinhaD);
   ObjectSetInteger(0, name, OBJPROP_STYLE, STYLE_DOT);
   ObjectSetInteger(0, name, OBJPROP_WIDTH, 1);
   ObjectSetInteger(0, name, OBJPROP_RAY_RIGHT, false);
   ObjectSetInteger(0, name, OBJPROP_SELECTABLE, false);
   ObjectSetInteger(0, name, OBJPROP_HIDDEN, true);
   ObjectSetInteger(0, name, OBJPROP_BACK, true);
}

void _ArmFib50Wait(bool isCall, string dir, int signalShift, datetime signalBarTime,
                   datetime entryBarTime, datetime signalTs, string signalKey, string tf, string fonte)
{
   if(g_fib50Active)
      _ClearFib50Pending(true, "replaced_by_new_signal");

   double hi = iHigh(NULL, 0, signalShift);
   double lo = iLow(NULL, 0, signalShift);
   double level = _CorrectionLevelHL(hi, lo);

   g_fib50Active = true;
   g_fib50IsCall = isCall;
   g_fib50Level = level;
   g_fib50SignalHigh = hi;
   g_fib50SignalLow = lo;
   g_fib50SignalBarTime = signalBarTime;
   g_fib50EntryBarTime = entryBarTime;
   g_fib50SignalTs = signalTs;
   g_fib50SignalKey = signalKey;
   g_fib50Tf = tf;
   g_fib50Fonte = fonte;
   g_fib50Dir = dir;

   _DrawFib50Level(signalBarTime, entryBarTime, level, isCall);

   if(!IsTesting())
      _SendCloudTrade(dir, tf, signalTs, signalKey, "arm", iOpen(NULL, 0, MathMax(0, signalShift - 1)),
                      Bid, level, "");

   if(InpLogsDetalhados)
      Print("AGUARDANDO 50% RD ", dir, " nivel=", DoubleToString(level, Digits),
            " signal=", TimeToString(signalBarTime, TIME_DATE|TIME_MINUTES),
            " entry=", TimeToString(entryBarTime, TIME_DATE|TIME_MINUTES));
}

void _ClearFib50Pending(bool sendCancel, string reason)
{
   if(!g_fib50Active)
   {
      g_fib50Active = false;
      return;
   }

   if(sendCancel && !IsTesting() && StringLen(g_fib50SignalKey) > 0)
      _SendCloudTrade(g_fib50Dir, g_fib50Tf, g_fib50SignalTs, g_fib50SignalKey, "cancel",
                      0.0, Bid, g_fib50Level, reason);

   g_fib50Active = false;
   g_fib50Level = 0.0;
   g_fib50SignalHigh = 0.0;
   g_fib50SignalLow = 0.0;
   g_fib50SignalBarTime = 0;
   g_fib50EntryBarTime = 0;
   g_fib50SignalTs = 0;
   g_fib50SignalKey = "";
   g_fib50Tf = "";
   g_fib50Fonte = "";
   g_fib50Dir = "";
}

void _CompleteFib50Entry(double entryPrice)
{
   if(!g_fib50Active) return;

   string dir = g_fib50Dir;
   datetime signalTs = g_fib50SignalTs;
   string signalKey = g_fib50SignalKey;
   string tf = g_fib50Tf;
   string fonte = g_fib50Fonte;
   datetime entryBarTime = g_fib50EntryBarTime;
   bool isCall = g_fib50IsCall;
   double level = g_fib50Level;

   g_confluenceCount++;
   g_signalsSent++;

   if(InpLogsDetalhados)
      Print("CONFLUENCIA 3/3 RD ", dir, " correcao ", DoubleToString(InpPctCorrecao, 0),
            "% @ ", DoubleToString(entryPrice, Digits), " nivel=", DoubleToString(level, Digits));

   _SendCloudTrade(dir, tf, signalTs, signalKey, "execute", entryPrice, entryPrice, level, "");
   if(!IsTesting())
      _NotifySignal(_Symbol, dir, tf);

   _ArmPendingResult(isCall, entryPrice, entryBarTime, signalTs, signalKey, tf, fonte);

   g_fib50Active = false;
   g_fib50Level = 0.0;
   g_fib50SignalKey = "";
   g_fib50EntryBarTime = 0;
}

void _ProcessFib50Pending()
{
   if(!g_fib50Active || !g_fib50Enabled) return;
   if(g_fib50EntryBarTime <= 0) return;

   datetime curBar = iTime(NULL, 0, 0);
   if(curBar < g_fib50EntryBarTime) return;

   if(curBar > g_fib50EntryBarTime)
   {
      g_fib50Miss++;
      if(InpLogsDetalhados)
         Print("50% NAO TOCOU RD ", g_fib50Dir, " - sinal descartado");
      _ClearFib50Pending(true, "fib50_no_touch");
      return;
   }

   if(_LiveTouchedCorrection(g_fib50IsCall, g_fib50Level))
   {
      double px = g_fib50Level;
      if(Bid > 0.0) px = Bid;
      _CompleteFib50Entry(px);
   }
}

void _FireReadySignal(string dir, int rd, int closedShift, datetime signalBarTime,
                      datetime entryBarTime, double defaultEntryPrice,
                      datetime signalTs, string signalKey, string tf, string fonte, bool sendLive)
{
   g_pairConfluence++;

   if(InpDesenharSetas)
      _DrawArrow(signalBarTime, dir,
                 (dir == "call" ? iLow(NULL, 0, closedShift) : iHigh(NULL, 0, closedShift)));
   if(InpDesenharBolinhaRD)
      _DrawRdMarker(signalBarTime, dir,
                    (dir == "call" ? iLow(NULL, 0, closedShift) : iHigh(NULL, 0, closedShift)));

   bool needFib = g_fib50Enabled;
   double level50 = _CorrectionLevelOfBar(closedShift);
   _DrawFib50Level(signalBarTime, entryBarTime, level50, (dir == "call"));

   if(needFib)
   {
      int entryShift = iBarShift(NULL, 0, entryBarTime, true);
      if(!sendLive)
      {
         if(entryShift <= 0) return;

         double eH = iHigh(NULL, 0, entryShift);
         double eL = iLow(NULL, 0, entryShift);
         if(!_BarTouchedCorrection(dir == "call", level50, eH, eL))
         {
            g_fib50Miss++;
            return;
         }

         g_confluenceCount++;
         double entryPrice = level50;
         string res = _ResolveOutcome(dir, entryPrice, iClose(NULL, 0, entryShift));
         _ApplyScore(res, false);
         _DrawResultLabel(entryBarTime, res, dir);
         return;
      }

      g_lastSignalBarTime = signalBarTime;
      _ArmFib50Wait(dir == "call", dir, closedShift, signalBarTime, entryBarTime,
                    signalTs, signalKey, tf, fonte);
      return;
   }

   if(sendLive)
      g_lastSignalBarTime = signalBarTime;

   g_confluenceCount++;

   if(!sendLive)
   {
      int entryShift = iBarShift(NULL, 0, entryBarTime, true);
      if(entryShift > 0)
      {
         string res = _ResolveOutcome(dir, defaultEntryPrice, iClose(NULL, 0, entryShift));
         _ApplyScore(res, false);
         _DrawResultLabel(entryBarTime, res, dir);
      }
      return;
   }

   g_signalsSent++;

   if(InpLogsDetalhados)
      Print("CONFLUENCIA RD ", dir, " seta+bolinha(", (rd > 0 ? "R" : "D"), ") @ ",
            TimeToString(signalBarTime, TIME_DATE|TIME_MINUTES));

   if(g_smartEntryEnabled && !IsTesting())
   {
      _ArmSmartEntry(dir == "call", defaultEntryPrice, entryBarTime, signalTs, signalKey, tf, fonte);
      return;
   }

   _SendExecute(dir, signalTs, signalKey, tf, fonte, defaultEntryPrice);
   _ArmPendingResult(dir == "call", defaultEntryPrice, entryBarTime, signalTs, signalKey, tf, fonte);
}

void _EvaluateClosedBarSignal(int closedShift, bool sendLive)
{
   if(g_paused && sendLive) return;
   if(closedShift < 1) return;
   if(sendLive && (g_fib50Active || g_smartActive || g_pendingActive)) return;

   datetime signalBarTime = iTime(NULL, 0, closedShift);
   if(signalBarTime <= 0) return;
   if(sendLive && signalBarTime == g_lastSignalBarTime) return;

   int arrow = _MaCrossAtShift(closedShift);
   int rd = _RdConfirmAtShift(closedShift);
   if(arrow == 0 && rd == 0) return;

   if(sendLive)
   {
      if(arrow != 0) g_arrowsSeen++;
      if(rd != 0) g_rdSeen++;
   }

   string arrowDir = _DirFromSignal(arrow);
   bool confluence = (arrow != 0 && _HasConfluence(arrowDir, rd));

   if(arrow != 0 && InpDesenharSetas && (confluence || InpDesenharSemConfluencia))
      _DrawArrow(signalBarTime, arrowDir,
                 (arrowDir == "call" ? iLow(NULL, 0, closedShift) : iHigh(NULL, 0, closedShift)));

   if(rd != 0 && InpDesenharBolinhaRD && (confluence || InpDesenharSemConfluencia))
      _DrawRdMarker(signalBarTime, (rd > 0 ? "call" : "put"),
                    (rd > 0 ? iLow(NULL, 0, closedShift) : iHigh(NULL, 0, closedShift)));

   if(!confluence) return;

   datetime entryBarTime = iTime(NULL, 0, closedShift - 1);
   if(entryBarTime <= 0) entryBarTime = signalBarTime + PeriodSeconds();

   double entryPrice = iOpen(NULL, 0, MathMax(0, closedShift - 1));
   if(entryPrice <= 0.0) entryPrice = iClose(NULL, 0, closedShift);

   datetime signalTs = signalBarTime;
   string tf = _GetTf();
   string fonte = _ResolveFonte("");
   string signalKey = _BuildSignalKey(_Symbol, arrowDir, tf, signalTs);

   _FireReadySignal(arrowDir, rd, closedShift, signalBarTime, entryBarTime, entryPrice,
                    signalTs, signalKey, tf, fonte, sendLive);
}

void _TryPreCloseSignal()
{
   if(g_paused || IsTesting()) return;
   if(InpPreCloseSegundos <= 0) return;
   if(g_smartActive || g_pendingActive || g_fib50Active) return;
   if(g_fib50Enabled) return;

   datetime barOpen = iTime(NULL, 0, 0);
   if(barOpen <= 0) return;
   int left = (int)(barOpen + PeriodSeconds() - TimeCurrent());
   if(left > InpPreCloseSegundos || left < 0) return;

   datetime signalBarTime = barOpen;
   if(signalBarTime == g_lastSignalBarTime) return;

   int arrow = _MaCrossAtShift(0);
   int rd = _RdConfirmAtShift(0);
   if(arrow == 0) return;

   string dir = _DirFromSignal(arrow);
   if(!_HasConfluence(dir, rd)) return;

   datetime entryBarTime = barOpen + PeriodSeconds();
   double entryPrice = Bid;
   if(entryPrice <= 0.0) entryPrice = Close[0];

   datetime signalTs = signalBarTime;
   string tf = _GetTf();
   string fonte = _ResolveFonte("");
   string signalKey = _BuildSignalKey(_Symbol, dir, tf, signalTs);

   _FireReadySignal(dir, rd, 0, signalBarTime, entryBarTime, entryPrice,
                    signalTs, signalKey, tf, fonte, true);
}

void _BackfillHistory()
{
   int bars = MathMin(Bars - 10, MathMax(50, InpCandlesBackfill));
   int start = bars;
   int need = MathMax(InpMaSlowPeriod, InpSignalPeriod) + 5;
   if(start <= need) return;

   ObjectsDeleteAll(0, RD_ARROW_PREFIX);
   ObjectsDeleteAll(0, RD_DOT_PREFIX);
   ObjectsDeleteAll(0, RD_RDTXT_PREFIX);
   ObjectsDeleteAll(0, RD_LABEL_PREFIX);
   ObjectsDeleteAll(0, RD_FIB_LINE_PREFIX);

   g_wins = 0;
   g_losses = 0;
   g_draws = 0;
   g_arrowsSeen = 0;
   g_rdSeen = 0;
   g_pairConfluence = 0;
   g_confluenceCount = 0;
   g_fib50Miss = 0;

   for(int sh = start; sh >= 2; sh--)
   {
      int arrow = _MaCrossAtShift(sh);
      int rd = _RdConfirmAtShift(sh);
      if(arrow != 0) g_arrowsSeen++;
      if(rd != 0) g_rdSeen++;
      _EvaluateClosedBarSignal(sh, false);
   }

   if(InpLogsDetalhados)
      Print("Backfill RD: W=", g_wins, " L=", g_losses, " D=", g_draws,
            " pair=", g_pairConfluence, " ok=", g_confluenceCount,
            " miss50=", g_fib50Miss,
            " acc=", DoubleToString(_AccuracyPct(), 1), "%",
            " fib50=", (g_fib50Enabled ? "on" : "off"));
}

//+------------------------------------------------------------------+
//| Resultado / placar                                                |
//+------------------------------------------------------------------+
void _ArmPendingResult(bool isCall, double entryPrice, datetime entryBarTime, datetime signalTs, string signalKey, string tf, string fonte)
{
   g_pendingActive = true;
   g_pendingIsCall = isCall;
   g_pendingEntryPrice = entryPrice;
   g_pendingEntryBarTime = entryBarTime;
   g_pendingSignalTs = signalTs;
   g_pendingSignalKey = signalKey;
   g_pendingTf = tf;
   g_pendingFonte = fonte;
   g_pendingIgnorePlacar = false;
}

void _ClearPendingResult()
{
   g_pendingActive = false;
   g_pendingEntryPrice = 0.0;
   g_pendingEntryBarTime = 0;
   g_pendingSignalTs = 0;
   g_pendingSignalKey = "";
   g_pendingIgnorePlacar = false;
}

void _ProcessPendingResult()
{
   if(!g_pendingActive) return;
   if(g_pendingEntryBarTime <= 0) return;

   int sh = iBarShift(NULL, 0, g_pendingEntryBarTime, true);
   if(sh < 0) return;
   // So resolve quando a vela de entrada ja fechou
   if(sh <= 0) return;

   double closePx = iClose(NULL, 0, sh);
   string dir = g_pendingIsCall ? "call" : "put";
   string res = _ResolveOutcome(dir, g_pendingEntryPrice, closePx);

   bool ignorePlacar = g_pendingIgnorePlacar;
   if(!ignorePlacar)
   {
      _ApplyScore(res, true);
      _DrawResultLabel(g_pendingEntryBarTime, res, dir);
   }

   if(InpEnviarResultadoNuvem && !IsTesting())
   {
      double pnl = 0.0;
      if(res == "win") pnl = 0.87;
      else if(res == "loss") pnl = -1.0;
      _SendCloudResult(_Symbol, dir, g_pendingTf, g_pendingSignalTs, g_pendingSignalKey,
                       res, pnl, closePx, iTime(NULL, 0, sh), g_pendingFonte);
   }

   if(InpLogsDetalhados)
      Print("Resultado RD ", dir, " ", res, " entry=", DoubleToString(g_pendingEntryPrice, Digits),
            " close=", DoubleToString(closePx, Digits),
            (ignorePlacar ? " [placar ignorado - filtro recalculado]" : ""),
            " placar W/L/D=", g_wins, "/", g_losses, "/", g_draws,
            " acc=", DoubleToString(_AccuracyPct(), 1), "%");

   _ClearPendingResult();
}

string _ResolveOutcome(string dir, double entry, double closePx)
{
   double tol = InpToleranciaResultadoPontos * Point;
   if(tol < 0) tol = 0;
   double diff = closePx - entry;
   string d = _NormalizeDirection(dir);

   if(MathAbs(diff) <= tol) return("draw");
   if(d == "call") return(diff > 0 ? "win" : "loss");
   if(d == "put") return(diff < 0 ? "win" : "loss");
   return("unknown");
}

void _ApplyScore(string res, bool countSignal)
{
   if(res == "win") g_wins++;
   else if(res == "loss") g_losses++;
   else if(res == "draw") g_draws++;
}

double _AccuracyPct()
{
   int decided = g_wins + g_losses;
   if(decided <= 0) return(0.0);
   return(100.0 * (double)g_wins / (double)decided);
}

//+------------------------------------------------------------------+
//| Entrada inteligente (ARM + EXECUTE)                               |
//+------------------------------------------------------------------+
double _PipSize()
{
   // Aproximacao: 10 pontos em 5 digitos / 1 ponto em 3 digitos JPY-like
   if(Digits == 3 || Digits == 5) return(10.0 * Point);
   return(Point);
}

void _ArmSmartEntry(bool isCall, double candleOpen, datetime entryBarTime, datetime signalTs, string signalKey, string tf, string fonte)
{
   double pip = _PipSize();
   double offset = MathMax(0.0, InpEntradaInteligentePips) * pip;
   double target = isCall ? (candleOpen - offset) : (candleOpen + offset);

   g_smartActive = true;
   g_smartIsCall = isCall;
   g_smartCandleOpen = candleOpen;
   g_smartTarget = target;
   g_smartSignalTs = signalTs;
   g_smartSignalKey = signalKey;
   g_smartTf = tf;
   g_smartFonte = fonte;
   g_smartPendingEntryBarTime = entryBarTime;

   if(InpEntradaInteligenteMaxWaitSeg > 0)
      g_smartDeadline = TimeCurrent() + InpEntradaInteligenteMaxWaitSeg;
   else
      g_smartDeadline = entryBarTime + PeriodSeconds();

   string dir = isCall ? "call" : "put";
   _SendCloudTrade(dir, tf, signalTs, signalKey, "arm", candleOpen, Bid, target, "");

   if(InpLogsDetalhados)
      Print("ARM RD ", dir, " open=", DoubleToString(candleOpen, Digits),
            " alvo=", DoubleToString(target, Digits));
}

void _ClearSmartPending()
{
   g_smartActive = false;
   g_smartCandleOpen = 0.0;
   g_smartTarget = 0.0;
   g_smartDeadline = 0;
   g_smartSignalKey = "";
   g_smartPendingEntryBarTime = 0;
}

void _CancelSmartPending(string reason)
{
   if(!g_smartActive) return;
   string dir = g_smartIsCall ? "call" : "put";
   _SendCloudTrade(dir, g_smartTf, g_smartSignalTs, g_smartSignalKey, "cancel",
                   g_smartCandleOpen, Bid, g_smartTarget, reason);
   if(InpLogsDetalhados)
      Print("CANCEL RD smart: ", reason);
   _ClearSmartPending();
}

bool _SmartPriceMatched(bool isCall, double bid)
{
   if(bid <= 0.0) return(false);
   if(isCall) return(bid <= g_smartTarget);
   return(bid >= g_smartTarget);
}

void _ProcessSmartPending()
{
   if(!g_smartActive) return;
   double bid = Bid;
   if(bid <= 0.0) return;

   if(_SmartPriceMatched(g_smartIsCall, bid))
   {
      string dir = g_smartIsCall ? "call" : "put";
      _SendCloudTrade(dir, g_smartTf, g_smartSignalTs, g_smartSignalKey, "execute",
                      g_smartCandleOpen, bid, g_smartTarget, "");
      _NotifySignal(_Symbol, dir, g_smartTf);
      _ArmPendingResult(g_smartIsCall, bid, g_smartPendingEntryBarTime,
                        g_smartSignalTs, g_smartSignalKey, g_smartTf, g_smartFonte);
      if(InpLogsDetalhados)
         Print("EXECUTE RD (smart) ", dir, " @ ", DoubleToString(bid, Digits));
      _ClearSmartPending();
      return;
   }

   if(g_smartDeadline > 0 && TimeCurrent() >= g_smartDeadline)
      _CancelSmartPending("smart_entry_timeout");
}

void _SendExecute(string dir, datetime signalTs, string signalKey, string tf, string fonte, double entryPrice)
{
   _SendCloudTrade(dir, tf, signalTs, signalKey, "execute", entryPrice, entryPrice, 0.0, "");
   if(!IsTesting())
      _NotifySignal(_Symbol, dir, tf);
}

//+------------------------------------------------------------------+
//| HTTP / API                                                        |
//+------------------------------------------------------------------+
bool _SendCloudTrade(string direction, string timeframe, datetime signalTs, string signalKey,
                     string action, double candleOpen, double triggerPrice, double targetPrice, string cancelReason)
{
   if(IsTesting()) return(false);

   string sym = _NormalizeSymbol(_Symbol);
   string dir = _NormalizeDirection(direction);
   string tf = _NormalizeTf(timeframe);
   string fonte = _ResolveFonte("");
   string act = _ToLower(StringTrimLeft(StringTrimRight(action)));
   if(StringLen(tf) == 0) tf = _GetTf();
   if(dir == "unknown") return(false);
   if(StringLen(act) == 0) act = "execute";

   string json = "{";
   if(StringLen(StringTrimLeft(StringTrimRight(InpIdRobo))) > 0)
      json += "\"robot_id\":\"" + InpIdRobo + "\",";
   json += "\"symbol\":\"" + sym + "\"";
   json += ",\"direction\":\"" + dir + "\"";
   json += ",\"timeframe\":\"" + tf + "\"";
   json += ",\"timestamp\":" + IntegerToString((int)signalTs);
   json += ",\"action\":\"" + act + "\"";
   json += ",\"fonte\":\"" + fonte + "\"";
   json += ",\"source\":\"metatrader\"";
   json += ",\"event\":\"signal\"";
   json += ",\"signal_key\":\"" + signalKey + "\"";
   json += ",\"pattern\":\"rd_confluence_arrow_rd_fib50\"";
   if(candleOpen > 0.0)
      json += ",\"candle_open\":" + DoubleToString(candleOpen, Digits);
   if(triggerPrice > 0.0)
      json += ",\"trigger_price\":" + DoubleToString(triggerPrice, Digits);
   if(targetPrice > 0.0)
      json += ",\"target_price\":" + DoubleToString(targetPrice, Digits);
   if(StringLen(cancelReason) > 0)
      json += ",\"cancel_reason\":\"" + cancelReason + "\"";
   if(act == "execute" || act == "arm")
      json += ",\"level_disarmed\":true";
   json += "}";

   string response = "";
   int status = 0;
   string label = "Sinal";
   if(act == "arm") label = "ARM";
   else if(act == "cancel") label = "Cancel";
   else if(act == "execute") label = "EXECUTE";

   bool ok = _PostJson(json, label, response, status);
   if(ok && InpLogsDetalhados && (act == "execute" || act == "arm"))
      Print("Sinal ", act, " (", sym, " ", dir, ") fonte=", fonte, " key=", signalKey);
   return(ok);
}

bool _SendCloudResult(string symbol, string direction, string timeframe, datetime signalTs, string signalKey,
                      string resultValue, double profitEstimate, double closePrice, datetime resolvedTs, string fonte)
{
   if(IsTesting()) return(false);

   string sym = _NormalizeSymbol(symbol);
   string dir = _NormalizeDirection(direction);
   string tf = _NormalizeTf(timeframe);
   if(StringLen(tf) == 0) tf = _GetTf();
   string resultNorm = _ToLower(StringTrimLeft(StringTrimRight(resultValue)));
   if(resultNorm != "win" && resultNorm != "loss" && resultNorm != "draw" && resultNorm != "unknown")
      resultNorm = "unknown";
   if(StringLen(signalKey) == 0 || signalTs <= 0) return(false);

   string resultLabel = "DRAW";
   if(resultNorm == "win") resultLabel = "WIN";
   else if(resultNorm == "loss") resultLabel = "LOSS";
   else if(resultNorm == "unknown") resultLabel = "UNKNOWN";

   string json = "{";
   if(StringLen(StringTrimLeft(StringTrimRight(InpIdRobo))) > 0)
      json += "\"robot_id\":\"" + InpIdRobo + "\",";
   json += "\"symbol\":\"" + sym + "\"";
   json += ",\"direction\":\"" + dir + "\"";
   json += ",\"timeframe\":\"" + tf + "\"";
   json += ",\"timestamp\":" + IntegerToString((int)signalTs);
   json += ",\"event\":\"signal_result\"";
   json += ",\"signal_key\":\"" + signalKey + "\"";
   json += ",\"result\":\"" + resultNorm + "\"";
   json += ",\"effective_result\":\"" + resultNorm + "\"";
   json += ",\"result_label\":\"" + resultLabel + "\"";
   json += ",\"profit_estimate\":" + DoubleToString(profitEstimate, 2);
   json += ",\"close_price\":" + DoubleToString(closePrice, Digits);
   json += ",\"resolved_ts\":" + IntegerToString((int)resolvedTs);
   json += ",\"fonte\":\"" + _ResolveFonte(fonte) + "\"";
   json += ",\"source\":\"metatrader\"";
   json += ",\"is_gale\":false";
   json += ",\"win_on_gale\":false";
   json += ",\"gale_level\":0";
   json += ",\"result_stage\":\"entry\"";
   json += ",\"status\":\"fechado / " + resultNorm + "\"";
   json += "}";

   string response = "";
   int status = 0;
   return(_PostJson(json, "Resultado", response, status));
}

bool _PostJson(string json, string requestLabel, string &responseText, int &statusCode)
{
   if(IsTesting())
   {
      responseText = "backtest_mode";
      statusCode = 0;
      return(false);
   }

   char data[];
   char result[];
   string result_headers;

   int len = StringLen(json);
   ArrayResize(data, len);
   for(int i = 0; i < len; i++)
      data[i] = (char)StringGetCharacter(json, i);

   string headers = "Content-Type: application/json\r\n";
   headers += "Accept: application/json\r\n";
   headers += "Authorization: Bearer " + InpTokenBearer + "\r\n";
   if(StringLen(StringTrimLeft(StringTrimRight(InpIdRobo))) > 0)
      headers += "X-Robot-Id: " + InpIdRobo + "\r\n";
   headers += "X-Client: mt4-rd-efraim-bridge\r\n";

   if(InpLogsVerbosos)
      Print(requestLabel, " HTTP req: url=", InpUrlApi, " json=", json);

   ResetLastError();
   statusCode = WebRequest("POST", InpUrlApi, headers, 3000, data, result, result_headers);
   responseText = CharArrayToString(result);

   if(statusCode == -1)
   {
      int err = GetLastError();
      if(err == 4060)
         Print("URL nao autorizada. Adicione 'https://gcsoftwares.com' em Ferramentas -> Opcoes -> Experts -> Permitir WebRequest.");
      else
         Print("Falha WebRequest. Codigo: ", err);
      return(false);
   }

   if(statusCode >= 200 && statusCode < 300)
   {
      if(InpLogsVerbosos)
         Print(requestLabel, " HTTP OK ", statusCode, " resp: ", responseText);
      return(true);
   }

   Print(requestLabel, " HTTP FAIL ", statusCode, ". Resposta: ", responseText);
   return(false);
}

void _NotifySignal(string symbol, string direction, string timeframe)
{
   string dirUp = _ToUpper(direction);
   string msg = "SINAL RD " + dirUp + " " + symbol + " " + timeframe;
   if(InpAlertaPopup) Alert(msg);
   if(InpAlertaSonoro)
   {
      string snd = StringTrimLeft(StringTrimRight(InpArquivoSom));
      if(StringLen(snd) == 0) snd = "alert.wav";
      PlaySound(snd);
   }
}

//+------------------------------------------------------------------+
//| Visual / UI                                                       |
//+------------------------------------------------------------------+
void _DrawArrow(datetime t, string dir, double price)
{
   string name = RD_ARROW_PREFIX + IntegerToString((int)t) + "_" + dir;
   if(ObjectFind(0, name) >= 0) ObjectDelete(0, name);

   double offset = InpOffsetSetaPontos * Point;
   bool isCall = (_NormalizeDirection(dir) == "call");
   double y = isCall ? (price - offset) : (price + offset);
   int code = isCall ? InpCodigoSetaCall : InpCodigoSetaPut;
   color clr = isCall ? InpCorCall : InpCorPut;

   ObjectCreate(0, name, OBJ_ARROW, 0, t, y);
   ObjectSetInteger(0, name, OBJPROP_ARROWCODE, code);
   ObjectSetInteger(0, name, OBJPROP_COLOR, clr);
   ObjectSetInteger(0, name, OBJPROP_WIDTH, 2);
   ObjectSetInteger(0, name, OBJPROP_SELECTABLE, false);
   ObjectSetInteger(0, name, OBJPROP_HIDDEN, true);
   ObjectSetInteger(0, name, OBJPROP_BACK, false);
}

void _DrawRdMarker(datetime t, string dir, double price)
{
   bool isCall = (_NormalizeDirection(dir) == "call");
   string letter = isCall ? "R" : "D";
   color clr = isCall ? InpCorBolinhaR : InpCorBolinhaD;
   double offset = InpOffsetBolinhaPontos * Point;
   double y = isCall ? (price - offset) : (price + offset);

   string dotName = RD_DOT_PREFIX + IntegerToString((int)t) + "_" + letter;
   if(ObjectFind(0, dotName) >= 0) ObjectDelete(0, dotName);
   ObjectCreate(0, dotName, OBJ_ARROW, 0, t, y);
   ObjectSetInteger(0, dotName, OBJPROP_ARROWCODE, InpCodigoBolinha);
   ObjectSetInteger(0, dotName, OBJPROP_COLOR, clr);
   ObjectSetInteger(0, dotName, OBJPROP_WIDTH, 3);
   ObjectSetInteger(0, dotName, OBJPROP_SELECTABLE, false);
   ObjectSetInteger(0, dotName, OBJPROP_HIDDEN, true);
   ObjectSetInteger(0, dotName, OBJPROP_BACK, false);

   string txtName = RD_RDTXT_PREFIX + IntegerToString((int)t) + "_" + letter;
   if(ObjectFind(0, txtName) >= 0) ObjectDelete(0, txtName);
   double yTxt = isCall ? (y - 8 * Point) : (y + 8 * Point);
   ObjectCreate(0, txtName, OBJ_TEXT, 0, t, yTxt);
   ObjectSetString(0, txtName, OBJPROP_TEXT, letter);
   ObjectSetInteger(0, txtName, OBJPROP_COLOR, clr);
   ObjectSetInteger(0, txtName, OBJPROP_FONTSIZE, 9);
   ObjectSetString(0, txtName, OBJPROP_FONT, "Arial Bold");
   ObjectSetInteger(0, txtName, OBJPROP_ANCHOR, ANCHOR_CENTER);
   ObjectSetInteger(0, txtName, OBJPROP_SELECTABLE, false);
   ObjectSetInteger(0, txtName, OBJPROP_HIDDEN, true);
}

void _DrawResultLabel(datetime t, string res, string dir)
{
   string name = RD_LABEL_PREFIX + IntegerToString((int)t);
   if(ObjectFind(0, name) >= 0) ObjectDelete(0, name);

   int sh = iBarShift(NULL, 0, t, false);
   if(sh < 0) sh = 0;
   double y = (dir == "call") ? iLow(NULL, 0, sh) - 25 * Point : iHigh(NULL, 0, sh) + 25 * Point;
   color clr = clrSilver;
   if(res == "win") clr = clrLime;
   else if(res == "loss") clr = clrTomato;
   else if(res == "draw") clr = clrGold;

   ObjectCreate(0, name, OBJ_TEXT, 0, t, y);
   ObjectSetString(0, name, OBJPROP_TEXT, _ToUpper(res));
   ObjectSetInteger(0, name, OBJPROP_COLOR, clr);
   ObjectSetInteger(0, name, OBJPROP_FONTSIZE, 8);
   ObjectSetString(0, name, OBJPROP_FONT, "Arial");
   ObjectSetInteger(0, name, OBJPROP_SELECTABLE, false);
   ObjectSetInteger(0, name, OBJPROP_HIDDEN, true);
}

void _CreateLabel(string name, int x, int y, string text, color clr, int fontSize)
{
   if(ObjectFind(0, name) < 0)
   {
      ObjectCreate(0, name, OBJ_LABEL, 0, 0, 0);
      ObjectSetInteger(0, name, OBJPROP_CORNER, CORNER_LEFT_UPPER);
      ObjectSetInteger(0, name, OBJPROP_SELECTABLE, false);
      ObjectSetInteger(0, name, OBJPROP_HIDDEN, true);
   }
   ObjectSetInteger(0, name, OBJPROP_XDISTANCE, x);
   ObjectSetInteger(0, name, OBJPROP_YDISTANCE, y);
   ObjectSetString(0, name, OBJPROP_TEXT, text);
   ObjectSetInteger(0, name, OBJPROP_COLOR, clr);
   ObjectSetInteger(0, name, OBJPROP_FONTSIZE, fontSize);
   ObjectSetString(0, name, OBJPROP_FONT, "Consolas");
}

void _CreateButton(string name, int x, int y, int w, int h, string text, color bg, color fg)
{
   if(ObjectFind(0, name) < 0)
   {
      ObjectCreate(0, name, OBJ_BUTTON, 0, 0, 0);
      ObjectSetInteger(0, name, OBJPROP_CORNER, CORNER_LEFT_UPPER);
      ObjectSetInteger(0, name, OBJPROP_SELECTABLE, true);
   }
   ObjectSetInteger(0, name, OBJPROP_XDISTANCE, x);
   ObjectSetInteger(0, name, OBJPROP_YDISTANCE, y);
   ObjectSetInteger(0, name, OBJPROP_XSIZE, w);
   ObjectSetInteger(0, name, OBJPROP_YSIZE, h);
   ObjectSetString(0, name, OBJPROP_TEXT, text);
   ObjectSetInteger(0, name, OBJPROP_BGCOLOR, bg);
   ObjectSetInteger(0, name, OBJPROP_COLOR, fg);
   ObjectSetInteger(0, name, OBJPROP_FONTSIZE, 9);
   ObjectSetInteger(0, name, OBJPROP_STATE, false);
}

void _BuildUi()
{
   int x = InpUiX;
   int y = InpUiY;

   if(ObjectFind(0, RD_PANEL_BG) < 0)
   {
      ObjectCreate(0, RD_PANEL_BG, OBJ_RECTANGLE_LABEL, 0, 0, 0);
      ObjectSetInteger(0, RD_PANEL_BG, OBJPROP_CORNER, CORNER_LEFT_UPPER);
      ObjectSetInteger(0, RD_PANEL_BG, OBJPROP_BGCOLOR, C'20,24,32');
      ObjectSetInteger(0, RD_PANEL_BG, OBJPROP_BORDER_TYPE, BORDER_FLAT);
      ObjectSetInteger(0, RD_PANEL_BG, OBJPROP_COLOR, C'60,70,90');
      ObjectSetInteger(0, RD_PANEL_BG, OBJPROP_BACK, false);
      ObjectSetInteger(0, RD_PANEL_BG, OBJPROP_SELECTABLE, false);
      ObjectSetInteger(0, RD_PANEL_BG, OBJPROP_HIDDEN, true);
   }
   ObjectSetInteger(0, RD_PANEL_BG, OBJPROP_XDISTANCE, x);
   ObjectSetInteger(0, RD_PANEL_BG, OBJPROP_YDISTANCE, y);
   ObjectSetInteger(0, RD_PANEL_BG, OBJPROP_XSIZE, 270);
   ObjectSetInteger(0, RD_PANEL_BG, OBJPROP_YSIZE, 220);

   _CreateLabel(RD_PANEL_TITLE, x + 10, y + 8, "RD Confluencia (Seta+R/D+50%)", clrWhite, 10);
   _CreateLabel(RD_PANEL_SCORE, x + 10, y + 30, "", clrSilver, 10);
   _CreateLabel(RD_PANEL_ACC, x + 10, y + 50, "", clrLime, 12);
   _CreateLabel(RD_PANEL_CONF, x + 10, y + 72, "", clrAqua, 9);
   _CreateLabel(RD_PANEL_MODE, x + 10, y + 92, "", clrGold, 9);
   _CreateLabel(RD_PANEL_STATUS, x + 10, y + 112, "", clrAqua, 9);

   _CreateButton(RD_BTN_FIB50, x + 10, y + 138, 240, 22, "50%: ON", C'30,90,70', clrWhite);
   _CreateButton(RD_BTN_SMART, x + 10, y + 166, 140, 22, "Modo: EXECUTE", C'40,60,100', clrWhite);
   _CreateButton(RD_BTN_PAUSE, x + 158, y + 166, 90, 22, "Pausar", C'100,50,40', clrWhite);
}

void _RefreshUi()
{
   if(!InpExibirUi) return;
   if(ObjectFind(0, RD_PANEL_SCORE) < 0)
      _BuildUi();

   int decided = g_wins + g_losses;
   string score = "W " + IntegerToString(g_wins) +
                  "  |  L " + IntegerToString(g_losses) +
                  "  |  D " + IntegerToString(g_draws);
   string acc = "Acertividade: " + DoubleToString(_AccuracyPct(), 1) + "%";
   if(decided > 0)
      acc += "  (" + IntegerToString(g_wins) + "/" + IntegerToString(decided) + ")";

   string mode = g_smartEntryEnabled ? "Entrada: ARM + EXECUTE" : "Entrada: EXECUTE direto";
   if(g_fib50Enabled)
      mode = "Filtro 50% ON | " + mode;

   string status = "Ativo";
   color statusClr = clrLime;
   if(g_paused)
   {
      status = "PAUSADO";
      statusClr = clrOrangeRed;
   }
   else if(g_fib50Active)
   {
      status = "Aguardando correcao 50%";
      statusClr = clrGold;
   }
   else if(g_smartActive)
   {
      status = "Aguardando preco (ARM)";
      statusClr = clrGold;
   }
   else if(g_pendingActive)
   {
      status = "Aguardando resultado";
      statusClr = clrDodgerBlue;
   }

   string confInfo = "OK:" + IntegerToString(g_confluenceCount) +
                     " Pair:" + IntegerToString(g_pairConfluence) +
                     " Miss50:" + IntegerToString(g_fib50Miss);

   ObjectSetString(0, RD_PANEL_SCORE, OBJPROP_TEXT, score);
   ObjectSetString(0, RD_PANEL_ACC, OBJPROP_TEXT, acc);
   ObjectSetInteger(0, RD_PANEL_ACC, OBJPROP_COLOR, (_AccuracyPct() >= 55.0 ? clrLime : (_AccuracyPct() >= 45.0 ? clrGold : clrTomato)));
   ObjectSetString(0, RD_PANEL_CONF, OBJPROP_TEXT, confInfo);
   ObjectSetString(0, RD_PANEL_MODE, OBJPROP_TEXT, mode);
   ObjectSetString(0, RD_PANEL_STATUS, OBJPROP_TEXT, status);
   ObjectSetInteger(0, RD_PANEL_STATUS, OBJPROP_COLOR, statusClr);

   if(ObjectFind(0, RD_BTN_FIB50) >= 0)
   {
      ObjectSetString(0, RD_BTN_FIB50, OBJPROP_TEXT, g_fib50Enabled ? "50%: ON (3a conf)" : "50%: OFF");
      ObjectSetInteger(0, RD_BTN_FIB50, OBJPROP_BGCOLOR, g_fib50Enabled ? C'30,90,70' : C'80,50,50');
   }
   if(ObjectFind(0, RD_BTN_SMART) >= 0)
      ObjectSetString(0, RD_BTN_SMART, OBJPROP_TEXT, g_smartEntryEnabled ? "Modo: ARM+EXEC" : "Modo: EXECUTE");
   if(ObjectFind(0, RD_BTN_PAUSE) >= 0)
   {
      ObjectSetString(0, RD_BTN_PAUSE, OBJPROP_TEXT, g_paused ? "Retomar" : "Pausar");
      ObjectSetInteger(0, RD_BTN_PAUSE, OBJPROP_BGCOLOR, g_paused ? C'40,100,50' : C'100,50,40');
   }

   Comment("RD | " + _Symbol + " " + _GetTf() +
           " | Acc " + DoubleToString(_AccuracyPct(), 1) + "% | OK " +
           IntegerToString(g_confluenceCount) + " | 50% " + (g_fib50Enabled ? "ON" : "OFF") +
           " | W/L/D " + IntegerToString(g_wins) + "/" + IntegerToString(g_losses) + "/" + IntegerToString(g_draws));
}

//+------------------------------------------------------------------+
//| Helpers                                                           |
//+------------------------------------------------------------------+
string _ToUpper(string s)
{
   int n = StringLen(s);
   for(int i = 0; i < n; i++)
   {
      int c = StringGetCharacter(s, i);
      if(c >= 97 && c <= 122) StringSetCharacter(s, i, (ushort)(c - 32));
   }
   return(s);
}

string _ToLower(string s)
{
   int n = StringLen(s);
   for(int i = 0; i < n; i++)
   {
      int c = StringGetCharacter(s, i);
      if(c >= 65 && c <= 90) StringSetCharacter(s, i, (ushort)(c + 32));
   }
   return(s);
}

string _NormalizeSymbol(string s)
{
   string t = _ToUpper(s);
   StringReplace(t, "/", "");
   StringReplace(t, "-", "");
   StringReplace(t, "_", "");
   StringReplace(t, ".", "");
   StringReplace(t, " ", "");
   return(t);
}

string _NormalizeDirection(string direction)
{
   string d = _ToUpper(StringTrimLeft(StringTrimRight(direction)));
   if(d == "CALL" || d == "BUY" || d == "UP") return("call");
   if(d == "PUT" || d == "SELL" || d == "DOWN") return("put");
   return("unknown");
}

string _ResolveFonte(string fonteOverride)
{
   string fonte = StringTrimLeft(StringTrimRight(fonteOverride));
   if(StringLen(fonte) == 0) fonte = StringTrimLeft(StringTrimRight(InpFonteSinal));
   if(StringLen(fonte) == 0) fonte = "rd_efraim";
   return(fonte);
}

string _GetTf()
{
   switch(Period())
   {
      case PERIOD_M1:  return("M1");
      case PERIOD_M5:  return("M5");
      case PERIOD_M15: return("M15");
      case PERIOD_M30: return("M30");
      case PERIOD_H1:  return("H1");
      case PERIOD_H4:  return("H4");
      case PERIOD_D1:  return("D1");
      case PERIOD_W1:  return("W1");
      case PERIOD_MN1: return("MN1");
      default:         return("M" + IntegerToString(Period()));
   }
}

string _NormalizeTf(string tf)
{
   string t = _ToUpper(StringTrimLeft(StringTrimRight(tf)));
   if(t == "") return("");
   if(t == "1") return("M1");
   if(t == "5") return("M5");
   if(t == "15") return("M15");
   if(t == "30") return("M30");
   if(t == "60") return("H1");
   if(t == "240") return("H4");
   if(t == "1440") return("D1");
   if(t == "M1" || t == "M5" || t == "M15" || t == "M30" || t == "H1" || t == "H4" || t == "D1" || t == "W1" || t == "MN1") return(t);
   return("");
}

string _ToHex2(int v)
{
   string hex = "0123456789ABCDEF";
   int hi = (v >> 4) & 15;
   int lo = v & 15;
   return(StringSubstr(hex, hi, 1) + StringSubstr(hex, lo, 1));
}

string _SignalHashSuffix(string seed)
{
   int h = 0;
   for(int i = 0; i < StringLen(seed); i++)
   {
      int c = StringGetCharacter(seed, i);
      h = (int)(((h * 131) + c) % 16777215);
   }
   return(_ToLower(_ToHex2((h >> 16) & 255) + _ToHex2((h >> 8) & 255) + _ToHex2(h & 255)));
}

string _BuildSignalKey(string symbol, string direction, string timeframe, datetime signalTs)
{
   string sym = _ToLower(_NormalizeSymbol(symbol));
   string dir = _NormalizeDirection(direction);
   string tf = _ToLower(_NormalizeTf(timeframe));
   if(StringLen(tf) == 0) tf = _ToLower(_GetTf());
   string seed = sym + "|" + dir + "|" + tf + "|" + IntegerToString((int)signalTs) + "|rd_confluence";
   return("sig_" + sym + "_" + dir + "_" + tf + "_" + IntegerToString((int)signalTs) + "_" + _SignalHashSuffix(seed));
}
