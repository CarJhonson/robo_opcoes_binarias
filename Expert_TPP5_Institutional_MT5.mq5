#property copyright "Copyright 2026, GC Softwares"
#property link      "https://gcsoftwares.com"
#property version   "1.30"
#property strict
#property description "EA TPP5 Institucional M5: Trend Pullback Price Action + Soros/Gale binario e TP/SL"

#include <Trade/Trade.mqh>

enum ENUM_TPP5_SCALPER_OPPOSITE_MODE
{
   TPP5_SCALPER_OPPOSITE_REVERSE = 0,
   TPP5_SCALPER_OPPOSITE_IGNORE = 1
};

#define TPP5_SCALPER_MAGIC 260707
#define TPP5_UI_REFRESH_MS 1000

enum ENUM_TPP5_SG_MODE
{
   TPP5_SG_WITH_LEVELS = 0,     // Gale com niveis + mao1/mao2
   TPP5_SG_SOROS_ONLY = 1,      // Somente Soros mao1/mao2 sem niveis
   TPP5_SG_FULL_RECOVERY = 2    // Recuperar prejuizo acumulado em 1 operacao (sem mao1/mao2)
};

input group "Conexao e Painel"
input string InpApiUrl = "https://gcsoftwares.com/api/signals"; // URL da API
input string InpBearerToken = "wcClv0vHJmGSXTuDBJOAJXMj7EKg0lDP9kVwKzu9KUAGp4o3IyjBGhXjWgGG66oC"; // Token Bearer
input string InpRobotId = "demo"; // ID do robo
input string InpSignalFonte = "tpp5"; // Fonte do sinal
input bool   InpSendPanelSignal = true; // Enviar sinal ao painel
input bool   InpEnableLog = true; // Logs detalhados

input group "TPP5 - Indicadores"
input int    InpFastEmaPeriod = 21; // EMA rapida
input int    InpSlowEmaPeriod = 200; // EMA lenta
input int    InpRsiPeriod = 14; // Periodo do RSI
input int    InpBollingerPeriod = 20; // Periodo da Bollinger
input double InpBollingerDeviation = 2.0; // Desvio da Bollinger
input int    InpAtrPeriod = 14; // Periodo do ATR
input int    InpAtrAverageBars = 20; // Media do ATR para filtro de volatilidade

input group "TPP5 - Checklist de Mercado"
input int    InpEmaSlopeLookback = 3; // Lookback da inclinacao da EMA 21
input double InpMinEmaSlopePrice = 0.30; // Inclinacao minima da EMA 21 em PRECO (ex.: 0.30 no XAU)
input double InpMinBandWidthPrice = 1.50; // Largura minima Bollinger em PRECO
input double InpBandCompressionRatio = 0.75; // Ratio minimo largura/media para evitar compressao
input double InpAtrVsAverageMinRatio = 0.85; // ATR minimo vs media (1.0 = estrito acima da media)
input int    InpPullbackLookbackBars = 8; // Lookback do pullback na EMA/banda
input double InpTouchTolerancePrice = 0.50; // Tolerancia de toque EMA/banda em PRECO
input int    InpExpiryMinutes = 5; // Expiracao virtual (1 vela M5)
input bool   InpRequireRejectionCandle = true; // Exigir martelo/engolfo/fechamento forte
input bool   InpAllowDirectionalClose = true; // Alternativa: candle na direcao da tendencia

input group "TPP5 - RSI e Price Action"
input double InpCallRsiMin = 38.0; // RSI minimo para CALL
input double InpCallRsiMax = 55.0; // RSI maximo para CALL (operacional ~40-50)
input double InpPutRsiMin = 45.0; // RSI minimo para PUT (operacional ~50-60)
input double InpPutRsiMax = 62.0; // RSI maximo para PUT
input double InpMinBodyPrice = 0.20; // Corpo minimo em PRECO (engolfo / fechamento forte)
input double InpHammerShadowBodyRatio = 1.8; // Ratio sombra/corpo do martelo
input double InpStrongCloseBodyRatio = 0.50; // Corpo minimo para fechamento forte

input group "Filtro de Noticias"
input bool   InpEnableNewsFilter = true; // Filtrar noticias de alto impacto
input int    InpNewsBlockBeforeMinutes = 30; // Minutos antes da noticia
input int    InpNewsBlockAfterMinutes = 30; // Minutos depois da noticia

input group "Filtro de Nivel Forte"
input bool   InpEnableLevelFilter = false; // Evitar nivel forte proximo (OFF no XAU por padrao)
input int    InpSwingLookbackBars = 60; // Lookback para suporte/resistencia
input int    InpSwingPivotWing = 3; // Forca do pivot (maior = menos micro-swings)
input double InpMinSwingSizePrice = 1.50; // Tamanho minimo do swing em PRECO
input double InpMinDistanceToLevelPrice = 2.00; // Distancia minima em PRECO (~20 pips de 0.10)

input group "Visual e Backfill"
input bool   InpAttachIndicatorsToChart = true; // Mostrar indicadores no grafico (EMA/BB/RSI)
input bool   InpDrawSignals = true; // Desenhar sinais
input bool   InpDrawTouchMarkers = true; // Desenhar toques
input bool   InpBackfillOnInit = true; // Reconstruir historico ao iniciar 
input int    InpBackfillBars = 5000; // Quantidade de candles do backfill
input color  InpCallColor = clrLime; // Cor do CALL
input color  InpPutColor = clrTomato; // Cor do PUT
input color  InpTouchLowerColor = clrAqua; // Cor do toque inferior
input color  InpTouchUpperColor = clrOrange; // Cor do toque superior

input group "Painel e Relatorio"
input bool   InpEnableScorePanel = true; // Mostrar placar e gestao na UI
input int    InpUiCorner = CORNER_LEFT_UPPER; // Canto do painel esquerdo
input int    InpUiAnchorX = 12; // Posicao X do painel esquerdo
input int    InpUiAnchorY = 12; // Posicao Y do painel esquerdo
input bool   InpSaveBacktestReportTxt = true; // Salvar relatorio TXT no backtest

input group "Gestao Soros/Gale - Opcoes Binarias"
input bool   InpEnableBinarySorosGale = false; // Ativar gestao Soros/Gale virtual
input ENUM_TPP5_SG_MODE InpBinarySgMode = TPP5_SG_WITH_LEVELS; // Modo da gestao binaria
input int    InpBinarySorosGaleLevels = 3; // Niveis maximos de gale
input double InpBinaryBaseStake = 1.0; // Stake base virtual de referencia
input double InpBinaryPayoutPercent = 85.0; // Payout % para calcular mao 2 e lucro (ex.: 85)
input bool   InpBinarySingleHandRecovery = false; // Recuperar cada nivel em uma mao

input group "Operacional TP/SL"
input bool   InpEnableScalperMode = false; // Abrir ordens reais TP/SL no MT5
input int    InpScalperTakeProfitPoints = 800; // Take profit em pontos
input int    InpScalperStopLossPoints = 500; // Stop loss em pontos
input bool   InpScalperAutoLotByMoney = true; // Calcular lote pelo risco em USD
input double InpScalperLots = 0.01; // Lote fixo
input double InpScalperStopLossUsd = 4.0; // Risco alvo em USD
input bool   InpScalperUseAtrTakeProfit = false; // TP por ATR
input bool   InpScalperUseAtrStopLoss = false; // SL por ATR
input int    InpScalperAtrPeriod = 14; // Periodo do ATR
input double InpScalperAtrTakeProfitMultiplier = 2.5; // Multiplicador ATR no TP
input double InpScalperAtrStopLossMultiplier = 1.5; // Multiplicador ATR no SL
input ENUM_TPP5_SCALPER_OPPOSITE_MODE InpScalperOppositeSignalMode = TPP5_SCALPER_OPPOSITE_REVERSE; // Sinal com ordem aberta
input bool   InpScalperInvertDirection = false; // Inverter direcao do TP/SL

input group "Gestao Soros/Gale - Operacional TP/SL"
input bool   InpEnableScalperSorosGale = false; // Ativar gestao Soros/Gale no lote
input ENUM_TPP5_SG_MODE InpOpsSgMode = TPP5_SG_WITH_LEVELS; // Modo da gestao operacional
// FULL_RECOVERY: sem mao1/mao2; loss soma prejuizo; proxima operacao tenta recuperar tudo no TP.
input int    InpScalperSorosGaleLevels = 3; // Niveis maximos de gale
input bool   InpScalperSingleHandRecovery = false; // Recuperar cada nivel em uma mao

CTrade   g_trade;
int      g_fastEmaHandle = INVALID_HANDLE;
int      g_slowEmaHandle = INVALID_HANDLE;
int      g_rsiHandle = INVALID_HANDLE;
int      g_bandsHandle = INVALID_HANDLE;
int      g_atrHandle = INVALID_HANDLE;
double   g_point = 0.0;
datetime g_lastClosedBarTime = 0;
datetime g_lastLiveSignalBarTime = 0;
bool     g_newsFilterUnavailableWarned = false;
ulong    g_lastUiRefreshMs = 0;

bool     g_pendingActive = false;
bool     g_pendingIsCall = false;
double   g_pendingEntryPrice = 0.0;
datetime g_pendingSignalBarTime = 0;
datetime g_pendingSignalTs = 0;
string   g_pendingSignalKey = "";
bool     g_indicatorsAttached = false;

int      g_scoreSignals = 0;
int      g_scoreWins = 0;
int      g_scoreLosses = 0;
int      g_scoreDraws = 0;
string   g_lastStatus = "Aguardando";
string   g_lastBlockReason = "-";
int      g_diagTrend = 0;
int      g_diagSlope = 0;
int      g_diagBands = 0;
int      g_diagAtr = 0;
int      g_diagNews = 0;
int      g_diagRsi = 0;
int      g_diagPullback = 0;
int      g_diagCandle = 0;
int      g_diagLevel = 0;
int      g_diagPeriod = 0;
int      g_diagOther = 0;
int      g_diagEvaluated = 0;

int      g_opsScoreSignals = 0;
int      g_opsScoreWins = 0;
int      g_opsScoreLosses = 0;
int      g_opsScoreDraws = 0;
int      g_opsMaxLossStreak = 0;
int      g_opsCurrentLossStreak = 0;

int      g_binMgmtLevel = 1;
int      g_binMgmtHand = 1;
bool     g_binMgmtCycleHadLoss = false;
double   g_binMgmtLossSumStake = 0.0;
double   g_binMgmtNextStake = 0.0;
double   g_binMgmtLevelBaseStake = 0.0; // 1a mao do nivel atual (para perda liquida)
int      g_binMgmtHighestLevel = 0;
int      g_binMgmtLevelCounts[];

int      g_opsMgmtLevel = 1;
int      g_opsMgmtHand = 1;
bool     g_opsMgmtCycleHadLoss = false;
double   g_opsMgmtLossSumMoney = 0.0;
double   g_opsMgmtNextRiskMoney = 0.0;
double   g_opsMgmtNextLots = 0.0;
int      g_opsMgmtHighestLevel = 0;
double   g_opsMgmtHighestLots = 0.0;
bool     g_opsMgmtPendingEntry = false;
double   g_opsMgmtPendingStakeMoney = 0.0;
double   g_opsMgmtPendingProfitMoney = 0.0;
double   g_opsMgmtPendingLots = 0.0;
int      g_opsMgmtPendingLevel = 1;
int      g_opsMgmtPendingHand = 1;
int      g_opsMgmtLevelCounts[];
ulong    g_opsTpPositionIds[];
ulong    g_opsMgmtPositionIds[];
double   g_opsMgmtPositionStakeMoney[];
double   g_opsMgmtPositionProfitMoney[];
double   g_opsMgmtPositionLots[];
int      g_opsMgmtPositionLevels[];
int      g_opsMgmtPositionHands[];

datetime g_backtestFirstResultTs = 0;
datetime g_backtestLastResultTs = 0;
string   g_backtestDateKeys[];
int      g_backtestDateWins[];
int      g_backtestDateLosses[];
int      g_backtestDateDraws[];
string   g_backtestYearKeys[];
int      g_backtestYearWins[];
int      g_backtestYearLosses[];
int      g_backtestYearDraws[];
string   g_opsBacktestDateKeys[];
int      g_opsBacktestDateWins[];
int      g_opsBacktestDateLosses[];
int      g_opsBacktestDateDraws[];
string   g_opsBacktestYearKeys[];
int      g_opsBacktestYearWins[];
int      g_opsBacktestYearLosses[];
int      g_opsBacktestYearDraws[];

bool ReadBufferValue(int handle,int bufferIndex,int shift,double &value)
{
   value = EMPTY_VALUE;
   if(handle == INVALID_HANDLE || shift < 0)
      return(false);

   double tmp[];
   ArraySetAsSeries(tmp,true);
   if(CopyBuffer(handle,bufferIndex,shift,1,tmp) != 1)
      return(false);
   value = tmp[0];
   return(value != EMPTY_VALUE);
}

string TrimText(string value)
{
   string out = value;
   StringTrimLeft(out);
   StringTrimRight(out);
   return(out);
}

string ToUpperText(string value)
{
   string out = value;
   StringToUpper(out);
   return(out);
}

string ToLowerText(string value)
{
   string out = value;
   StringToLower(out);
   return(out);
}

string NormalizeDirection(string direction)
{
   string d = ToLowerText(TrimText(direction));
   if(d == "call" || d == "buy" || d == "up") return("call");
   if(d == "put" || d == "sell" || d == "down") return("put");
   return("unknown");
}

string GetTimeframeString()
{
   if(_Period == PERIOD_M1) return("M1");
   if(_Period == PERIOD_M5) return("M5");
   if(_Period == PERIOD_M15) return("M15");
   if(_Period == PERIOD_M30) return("M30");
   if(_Period == PERIOD_H1) return("H1");
   if(_Period == PERIOD_H4) return("H4");
   return(IntegerToString((int)_Period));
}

datetime HistoricalSignalTimestamp(int signalShift)
{
   datetime signalBar = iTime(_Symbol,_Period,signalShift);
   if(signalBar <= 0) return(0);
   int tfSeconds = PeriodSeconds(_Period);
   if(tfSeconds <= 0) tfSeconds = 60;
   return(signalBar + tfSeconds);
}

bool EnsureHandles()
{
   if(g_fastEmaHandle == INVALID_HANDLE)
      g_fastEmaHandle = iMA(_Symbol,_Period,MathMax(2,InpFastEmaPeriod),0,MODE_EMA,PRICE_CLOSE);
   if(g_slowEmaHandle == INVALID_HANDLE)
      g_slowEmaHandle = iMA(_Symbol,_Period,MathMax(2,InpSlowEmaPeriod),0,MODE_EMA,PRICE_CLOSE);
   if(g_rsiHandle == INVALID_HANDLE)
      g_rsiHandle = iRSI(_Symbol,_Period,MathMax(2,InpRsiPeriod),PRICE_CLOSE);
   if(g_bandsHandle == INVALID_HANDLE)
      g_bandsHandle = iBands(_Symbol,_Period,MathMax(2,InpBollingerPeriod),0,InpBollingerDeviation,PRICE_CLOSE);
   if(g_atrHandle == INVALID_HANDLE)
      g_atrHandle = iATR(_Symbol,_Period,MathMax(1,InpAtrPeriod));

   return(g_fastEmaHandle != INVALID_HANDLE
          && g_slowEmaHandle != INVALID_HANDLE
          && g_rsiHandle != INVALID_HANDLE
          && g_bandsHandle != INVALID_HANDLE
          && g_atrHandle != INVALID_HANDLE);
}

void _AttachChartIndicatorsIfNeeded()
{
   if(!InpAttachIndicatorsToChart) return;
   if(g_indicatorsAttached) return;
   if(!EnsureHandles()) return;

   bool ok = true;
   if(!ChartIndicatorAdd(0, 0, g_bandsHandle)) ok = false;
   if(!ChartIndicatorAdd(0, 0, g_fastEmaHandle)) ok = false;
   if(!ChartIndicatorAdd(0, 0, g_slowEmaHandle)) ok = false;
   if(!ChartIndicatorAdd(0, 1, g_rsiHandle)) ok = false;

   g_indicatorsAttached = true;
   if(InpEnableLog)
      Print("TPP5: indicadores anexados ao grafico. ok=", (ok ? "true" : "false"));
   ChartRedraw(0);
}

bool SymbolUsesNewsCurrency(string currencyCode)
{
   string code = ToUpperText(TrimText(currencyCode));
   if(code == "") return(false);

   string baseCurrency = ToUpperText(SymbolInfoString(_Symbol,SYMBOL_CURRENCY_BASE));
   string profitCurrency = ToUpperText(SymbolInfoString(_Symbol,SYMBOL_CURRENCY_PROFIT));
   string marginCurrency = ToUpperText(SymbolInfoString(_Symbol,SYMBOL_CURRENCY_MARGIN));
   if(baseCurrency == code || profitCurrency == code || marginCurrency == code)
      return(true);
   return(StringFind(ToUpperText(_Symbol),code) >= 0);
}

bool FindBlockingNewsEvent(datetime signalTs,MqlCalendarValue &matchValue,MqlCalendarEvent &matchEvent,string &matchCurrency)
{
   matchCurrency = "";
   if(!InpEnableNewsFilter) return(false);
   if(MQLInfoInteger(MQL_TESTER) != 0)
   {
      if(InpEnableLog && !g_newsFilterUnavailableWarned)
      {
         Print("Filtro de noticias: calendario economico do MT5 nao esta disponivel no tester. Filtro ignorado.");
         g_newsFilterUnavailableWarned = true;
      }
      return(false);
   }

   string baseCurrency = ToUpperText(SymbolInfoString(_Symbol,SYMBOL_CURRENCY_BASE));
   string profitCurrency = ToUpperText(SymbolInfoString(_Symbol,SYMBOL_CURRENCY_PROFIT));
   string currencies[3];
   int currenciesCount = 0;
   if(SymbolUsesNewsCurrency(baseCurrency))
      currencies[currenciesCount++] = baseCurrency;
   if(profitCurrency != "" && profitCurrency != baseCurrency && SymbolUsesNewsCurrency(profitCurrency))
      currencies[currenciesCount++] = profitCurrency;
   if(currenciesCount == 0)
      return(false);

   datetime windowFrom = signalTs - (MathMax(0,InpNewsBlockBeforeMinutes) * 60);
   datetime windowTo = signalTs + (MathMax(0,InpNewsBlockAfterMinutes) * 60);
   bool found = false;
   long bestDistance = LONG_MAX;

   for(int c=0; c<currenciesCount; c++)
   {
      MqlCalendarValue values[];
      ResetLastError();
      int count = CalendarValueHistory(values,windowFrom,windowTo,NULL,currencies[c]);
      if(count < 0)
      {
         if(InpEnableLog && !g_newsFilterUnavailableWarned)
         {
            Print("Filtro de noticias: falha ao consultar calendario. erro=",GetLastError());
            g_newsFilterUnavailableWarned = true;
         }
         continue;
      }

      for(int i=0; i<count; i++)
      {
         if(values[i].time <= 0)
            continue;
         MqlCalendarEvent eventInfo;
         if(!CalendarEventById(values[i].event_id,eventInfo))
            continue;
         if(eventInfo.importance != CALENDAR_IMPORTANCE_HIGH)
            continue;

         long distance = (long)MathAbs((double)(values[i].time - signalTs));
         if(!found || distance < bestDistance)
         {
            found = true;
            bestDistance = distance;
            matchValue = values[i];
            matchEvent = eventInfo;
            matchCurrency = currencies[c];
         }
      }
   }

   return(found);
}

string NewsBlockReasonText(string currency,MqlCalendarValue &valueInfo,MqlCalendarEvent &eventInfo,datetime signalTs)
{
   int diffMinutes = (int)MathRound((double)(valueInfo.time - signalTs) / 60.0);
   string whenText = "agora";
   if(diffMinutes > 0)
      whenText = StringFormat("em %d min",diffMinutes);
   else if(diffMinutes < 0)
      whenText = StringFormat("ha %d min",MathAbs(diffMinutes));
   string eventName = eventInfo.name;
   if(eventName == "")
      eventName = "evento sem nome";
   return(StringFormat("%s 3 estrelas: %s (%s)",ToUpperText(currency),eventName,whenText));
}

bool WouldBlockSignalByNews(datetime signalTs,string &reason)
{
   reason = "";
   MqlCalendarValue newsValue;
   MqlCalendarEvent newsEvent;
   string newsCurrency = "";
   if(!FindBlockingNewsEvent(signalTs,newsValue,newsEvent,newsCurrency))
      return(false);
   reason = NewsBlockReasonText(newsCurrency,newsValue,newsEvent,signalTs);
   return(true);
}

bool IsSwingHigh(int shift,int wing)
{
   if(shift < wing || shift + wing >= Bars(_Symbol,_Period))
      return(false);
   double pivot = iHigh(_Symbol,_Period,shift);
   for(int i=1; i<=wing; i++)
   {
      if(iHigh(_Symbol,_Period,shift - i) >= pivot) return(false);
      if(iHigh(_Symbol,_Period,shift + i) > pivot) return(false);
   }
   return(true);
}

bool IsSwingLow(int shift,int wing)
{
   if(shift < wing || shift + wing >= Bars(_Symbol,_Period))
      return(false);
   double pivot = iLow(_Symbol,_Period,shift);
   for(int i=1; i<=wing; i++)
   {
      if(iLow(_Symbol,_Period,shift - i) <= pivot) return(false);
      if(iLow(_Symbol,_Period,shift + i) < pivot) return(false);
   }
   return(true);
}

double DistanceToStrongLevelPrice(string direction,int signalShift)
{
   if(!InpEnableLevelFilter) return(DBL_MAX);
   int wing = MathMax(1,InpSwingPivotWing);
   int maxShift = MathMin(Bars(_Symbol,_Period) - wing - 1, signalShift + MathMax(10,InpSwingLookbackBars));
   double closePrice = iClose(_Symbol,_Period,signalShift);
   if(closePrice <= 0.0) return(DBL_MAX);
   double minSwingSize = MathMax(0.0, InpMinSwingSizePrice);

   double bestDistance = DBL_MAX;
   string dir = NormalizeDirection(direction);
   for(int shift = signalShift + 1; shift <= maxShift; shift++)
   {
      if(dir == "call")
      {
         if(!IsSwingHigh(shift,wing)) continue;
         double level = iHigh(_Symbol,_Period,shift);
         if(level <= closePrice) continue;
         double leftLow = iLow(_Symbol,_Period,shift + wing);
         double rightLow = iLow(_Symbol,_Period,MathMax(0, shift - wing));
         double prominence = level - MathMax(leftLow, rightLow);
         if(minSwingSize > 0.0 && prominence < minSwingSize) continue;
         double distance = level - closePrice;
         if(distance < bestDistance)
            bestDistance = distance;
      }
      else if(dir == "put")
      {
         if(!IsSwingLow(shift,wing)) continue;
         double level = iLow(_Symbol,_Period,shift);
         if(level >= closePrice) continue;
         double leftHigh = iHigh(_Symbol,_Period,shift + wing);
         double rightHigh = iHigh(_Symbol,_Period,MathMax(0, shift - wing));
         double prominence = MathMin(leftHigh, rightHigh) - level;
         if(minSwingSize > 0.0 && prominence < minSwingSize) continue;
         double distance = closePrice - level;
         if(distance < bestDistance)
            bestDistance = distance;
      }
   }
   return(bestDistance);
}

double BodySize(int shift)
{
   return(MathAbs(iClose(_Symbol,_Period,shift) - iOpen(_Symbol,_Period,shift)));
}

double BodyPoints(int shift)
{
   if(g_point <= 0.0) return(0.0);
   return(BodySize(shift) / g_point);
}

double LowerWick(int shift)
{
   double bodyBottom = MathMin(iOpen(_Symbol,_Period,shift), iClose(_Symbol,_Period,shift));
   return(bodyBottom - iLow(_Symbol,_Period,shift));
}

double UpperWick(int shift)
{
   double bodyTop = MathMax(iOpen(_Symbol,_Period,shift), iClose(_Symbol,_Period,shift));
   return(iHigh(_Symbol,_Period,shift) - bodyTop);
}

bool IsBullishEngulfing(int shift)
{
   if(shift + 1 >= Bars(_Symbol,_Period)) return(false);
   double o1 = iOpen(_Symbol,_Period,shift), c1 = iClose(_Symbol,_Period,shift);
   double o2 = iOpen(_Symbol,_Period,shift + 1), c2 = iClose(_Symbol,_Period,shift + 1);
   if(c1 <= o1 || c2 >= o2) return(false);
   if(BodySize(shift) < InpMinBodyPrice || BodySize(shift + 1) < InpMinBodyPrice) return(false);
   return(o1 <= c2 && c1 >= o2);
}

bool IsBearishEngulfing(int shift)
{
   if(shift + 1 >= Bars(_Symbol,_Period)) return(false);
   double o1 = iOpen(_Symbol,_Period,shift), c1 = iClose(_Symbol,_Period,shift);
   double o2 = iOpen(_Symbol,_Period,shift + 1), c2 = iClose(_Symbol,_Period,shift + 1);
   if(c1 >= o1 || c2 <= o2) return(false);
   if(BodySize(shift) < InpMinBodyPrice || BodySize(shift + 1) < InpMinBodyPrice) return(false);
   return(o1 >= c2 && c1 <= o2);
}

bool IsHammer(int shift)
{
   double range = iHigh(_Symbol,_Period,shift) - iLow(_Symbol,_Period,shift);
   if(range <= 0.0) return(false);
   double body = BodySize(shift);
   // Martelo tipicamente tem corpo pequeno; nao exigir corpo minimo grande.
   if(body > range * 0.45) return(false);
   double lower = LowerWick(shift);
   double upper = UpperWick(shift);
   double bodySafe = MathMax(body, g_point);
   return(lower >= bodySafe * InpHammerShadowBodyRatio && upper <= bodySafe * 0.40
          && iClose(_Symbol,_Period,shift) >= iOpen(_Symbol,_Period,shift));
}

bool IsShootingStar(int shift)
{
   double range = iHigh(_Symbol,_Period,shift) - iLow(_Symbol,_Period,shift);
   if(range <= 0.0) return(false);
   double body = BodySize(shift);
   if(body > range * 0.45) return(false);
   double lower = LowerWick(shift);
   double upper = UpperWick(shift);
   double bodySafe = MathMax(body, g_point);
   return(upper >= bodySafe * InpHammerShadowBodyRatio && lower <= bodySafe * 0.40
          && iClose(_Symbol,_Period,shift) <= iOpen(_Symbol,_Period,shift));
}

bool IsStrongBullishClose(int shift)
{
   double range = iHigh(_Symbol,_Period,shift) - iLow(_Symbol,_Period,shift);
   if(range <= 0.0) return(false);
   double body = BodySize(shift);
   if(body / range < InpStrongCloseBodyRatio) return(false);
   return(iClose(_Symbol,_Period,shift) > iOpen(_Symbol,_Period,shift));
}

bool IsStrongBearishClose(int shift)
{
   double range = iHigh(_Symbol,_Period,shift) - iLow(_Symbol,_Period,shift);
   if(range <= 0.0) return(false);
   double body = BodySize(shift);
   if(body / range < InpStrongCloseBodyRatio) return(false);
   return(iClose(_Symbol,_Period,shift) < iOpen(_Symbol,_Period,shift));
}

bool IsBullishRejectionCandle(int shift)
{
   if(IsHammer(shift) || IsBullishEngulfing(shift) || IsStrongBullishClose(shift))
      return(true);
   if(InpAllowDirectionalClose && iClose(_Symbol,_Period,shift) > iOpen(_Symbol,_Period,shift)
      && BodySize(shift) >= InpMinBodyPrice)
      return(true);
   return(false);
}

bool IsBearishRejectionCandle(int shift)
{
   if(IsShootingStar(shift) || IsBearishEngulfing(shift) || IsStrongBearishClose(shift))
      return(true);
   if(InpAllowDirectionalClose && iClose(_Symbol,_Period,shift) < iOpen(_Symbol,_Period,shift)
      && BodySize(shift) >= InpMinBodyPrice)
      return(true);
   return(false);
}

bool TouchesLevel(int shift,double levelPrice,bool fromAbove)
{
   double tol = MathMax(0.0, InpTouchTolerancePrice);
   double low = iLow(_Symbol,_Period,shift);
   double high = iHigh(_Symbol,_Period,shift);
   if(fromAbove)
      return(low <= (levelPrice + tol) && high >= (levelPrice - tol));
   return(high >= (levelPrice - tol) && low <= (levelPrice + tol));
}

bool FindPullback(bool forCall,int signalShift,int &touchShift,double &touchPrice)
{
   touchShift = -1;
   touchPrice = 0.0;
   int endShift = signalShift + MathMax(0, InpPullbackLookbackBars);
   for(int shift = signalShift; shift <= endShift; shift++)
   {
      double emaFast = 0.0, lowerBand = 0.0, upperBand = 0.0;
      if(!ReadBufferValue(g_fastEmaHandle, 0, shift, emaFast)) continue;
      if(!ReadBufferValue(g_bandsHandle, 2, shift, lowerBand)) continue;
      if(!ReadBufferValue(g_bandsHandle, 1, shift, upperBand)) continue;
      if(forCall)
      {
         if(TouchesLevel(shift, emaFast, true))
         {
            touchShift = shift;
            touchPrice = emaFast;
            return(true);
         }
         if(TouchesLevel(shift, lowerBand, true))
         {
            touchShift = shift;
            touchPrice = lowerBand;
            return(true);
         }
      }
      else
      {
         if(TouchesLevel(shift, emaFast, false))
         {
            touchShift = shift;
            touchPrice = emaFast;
            return(true);
         }
         if(TouchesLevel(shift, upperBand, false))
         {
            touchShift = shift;
            touchPrice = upperBand;
            return(true);
         }
      }
   }
   return(false);
}

double AverageAtr(int startShift,int bars)
{
   if(!EnsureHandles() || bars <= 0) return(0.0);
   double sum = 0.0;
   int count = 0;
   for(int i = startShift; i < startShift + bars; i++)
   {
      double atrValue = 0.0;
      if(!ReadBufferValue(g_atrHandle, 0, i, atrValue) || atrValue <= 0.0)
         continue;
      sum += atrValue;
      count++;
   }
   if(count <= 0) return(0.0);
   return(sum / count);
}

double AverageBandWidthPrice(int startShift,int bars)
{
   double sum = 0.0;
   int count = 0;
   for(int i = startShift; i < startShift + bars; i++)
   {
      double upper = 0.0, lower = 0.0;
      if(!ReadBufferValue(g_bandsHandle, 1, i, upper)) continue;
      if(!ReadBufferValue(g_bandsHandle, 2, i, lower)) continue;
      sum += (upper - lower);
      count++;
   }
   if(count <= 0) return(0.0);
   return(sum / count);
}

bool PassesMarketChecklist(int signalShift,bool bullishTrend,string &blockReason)
{
   blockReason = "";
   double emaFast1 = 0.0, emaFastSlopeRef = 0.0, emaSlow1 = 0.0;
   double upper1 = 0.0, lower1 = 0.0, atr1 = 0.0;
   if(!ReadBufferValue(g_fastEmaHandle,0,signalShift,emaFast1))
   {
      blockReason = "Indicador EMA indisponivel";
      return(false);
   }
   if(!ReadBufferValue(g_fastEmaHandle,0,signalShift + MathMax(1,InpEmaSlopeLookback),emaFastSlopeRef))
   {
      blockReason = "Indicador EMA slope indisponivel";
      return(false);
   }
   if(!ReadBufferValue(g_slowEmaHandle,0,signalShift,emaSlow1))
   {
      blockReason = "Indicador EMA200 indisponivel";
      return(false);
   }
   if(!ReadBufferValue(g_bandsHandle,1,signalShift,upper1))
   {
      blockReason = "Indicador Bollinger indisponivel";
      return(false);
   }
   if(!ReadBufferValue(g_bandsHandle,2,signalShift,lower1))
   {
      blockReason = "Indicador Bollinger indisponivel";
      return(false);
   }
   if(!ReadBufferValue(g_atrHandle,0,signalShift,atr1))
   {
      blockReason = "Indicador ATR indisponivel";
      return(false);
   }

   datetime signalTs = HistoricalSignalTimestamp(signalShift);
   string newsReason = "";
   if(WouldBlockSignalByNews(signalTs,newsReason))
   {
      blockReason = newsReason;
      return(false);
   }

   bool trendOk = (bullishTrend ? (emaFast1 > emaSlow1) : (emaFast1 < emaSlow1));
   if(!trendOk)
   {
      blockReason = (bullishTrend ? "Sem tendencia de alta (EMA21<=EMA200)" : "Sem tendencia de baixa (EMA21>=EMA200)");
      return(false);
   }

   double emaSlopePrice = emaFast1 - emaFastSlopeRef;
   if(bullishTrend && emaSlopePrice < InpMinEmaSlopePrice)
   {
      blockReason = "EMA 21 sem inclinacao de alta";
      return(false);
   }
   if(!bullishTrend && (-emaSlopePrice) < InpMinEmaSlopePrice)
   {
      blockReason = "EMA 21 sem inclinacao de baixa";
      return(false);
   }

   double bandWidthPrice = upper1 - lower1;
   if(bandWidthPrice < InpMinBandWidthPrice)
   {
      blockReason = "Bollinger comprimida";
      return(false);
   }
   double avgBandWidth = AverageBandWidthPrice(signalShift, MathMax(5, InpAtrAverageBars));
   if(avgBandWidth > 0.0 && bandWidthPrice < (avgBandWidth * InpBandCompressionRatio))
   {
      blockReason = "Bollinger sem abertura suficiente";
      return(false);
   }

   double avgAtr = AverageAtr(signalShift, MathMax(5, InpAtrAverageBars));
   double atrMinRatio = MathMax(0.50, InpAtrVsAverageMinRatio);
   if(avgAtr > 0.0 && atr1 < (avgAtr * atrMinRatio))
   {
      blockReason = "ATR abaixo da media";
      return(false);
   }

   return(true);
}

void RegisterBlockReason(const string reason)
{
   string r = ToLowerText(reason);
   if(StringFind(r, "indicador") >= 0) g_diagOther++;
   else if(StringFind(r, "tendencia") >= 0) g_diagTrend++;
   else if(StringFind(r, "inclinacao") >= 0) g_diagSlope++;
   else if(StringFind(r, "bollinger") >= 0) g_diagBands++;
   else if(StringFind(r, "atr") >= 0) g_diagAtr++;
   else if(StringFind(r, "noticia") >= 0 || StringFind(r, "estrelas") >= 0) g_diagNews++;
   else if(StringFind(r, "rsi") >= 0) g_diagRsi++;
   else if(StringFind(r, "pullback") >= 0) g_diagPullback++;
   else if(StringFind(r, "rejeicao") >= 0 || StringFind(r, "candle") >= 0) g_diagCandle++;
   else if(StringFind(r, "resistencia") >= 0 || StringFind(r, "suporte") >= 0 || StringFind(r, "nivel") >= 0) g_diagLevel++;
   else if(StringFind(r, "m5") >= 0) g_diagPeriod++;
   else g_diagOther++;
}

void ResetDiagCounters()
{
   g_diagTrend = 0;
   g_diagSlope = 0;
   g_diagBands = 0;
   g_diagAtr = 0;
   g_diagNews = 0;
   g_diagRsi = 0;
   g_diagPullback = 0;
   g_diagCandle = 0;
   g_diagLevel = 0;
   g_diagPeriod = 0;
   g_diagOther = 0;
   g_diagEvaluated = 0;
}

void PrintDiagCounters(const string context)
{
   if(!InpEnableLog) return;
   Print("TPP5 diagnostico (", context, "): avaliados=", g_diagEvaluated,
         " | tendencia=", g_diagTrend,
         " | slope=", g_diagSlope,
         " | banda=", g_diagBands,
         " | atr=", g_diagAtr,
         " | noticias=", g_diagNews,
         " | rsi=", g_diagRsi,
         " | pullback=", g_diagPullback,
         " | candle=", g_diagCandle,
         " | nivel=", g_diagLevel,
         " | periodo=", g_diagPeriod,
         " | outros=", g_diagOther,
         " | sinais=", g_scoreSignals);
}

bool EvaluateSignalCandidate(int signalShift,string &direction,datetime &touchBarTime,double &touchBandPrice,string &blockReason)
{
   direction = "";
   touchBarTime = 0;
   touchBandPrice = 0.0;
   blockReason = "";
   g_diagEvaluated++;

   if(_Period != PERIOD_M5)
   {
      blockReason = "EA projetado para M5";
      RegisterBlockReason(blockReason);
      return(false);
   }
   if(signalShift < 1) return(false);
   if(Bars(_Symbol,_Period) < (MathMax(InpSlowEmaPeriod,InpBollingerPeriod) + InpSwingPivotWing + 30))
      return(false);
   if(!EnsureHandles()) return(false);

   double rsi1 = 0.0, rsi2 = 0.0;
   if(!ReadBufferValue(g_rsiHandle,0,signalShift,rsi1))
   {
      blockReason = "Indicador RSI indisponivel";
      RegisterBlockReason(blockReason);
      return(false);
   }
   if(!ReadBufferValue(g_rsiHandle,0,signalShift + 1,rsi2))
   {
      blockReason = "Indicador RSI indisponivel";
      RegisterBlockReason(blockReason);
      return(false);
   }

   int touchShift = -1;
   double touchPrice = 0.0;
   string callReason = "";
   string putReason = "";

   // ----- CALL -----
   if(PassesMarketChecklist(signalShift, true, callReason))
   {
      if(!(rsi1 >= InpCallRsiMin && rsi1 <= InpCallRsiMax && rsi1 > rsi2))
         callReason = StringFormat("CALL RSI fora da zona (%.1f)", rsi1);
      else if(!FindPullback(true, signalShift, touchShift, touchPrice))
         callReason = "CALL sem pullback EMA21/banda";
      else if(InpRequireRejectionCandle && !IsBullishRejectionCandle(signalShift))
         callReason = "CALL sem candle de rejeicao";
      else
      {
         double distanceToResistance = DistanceToStrongLevelPrice("call",signalShift);
         if(InpEnableLevelFilter && distanceToResistance <= InpMinDistanceToLevelPrice)
            callReason = StringFormat("CALL perto de resistencia (%.2f)",distanceToResistance);
         else
         {
            direction = "call";
            touchBarTime = iTime(_Symbol,_Period,touchShift);
            touchBandPrice = touchPrice;
            return(true);
         }
      }
   }

   // ----- PUT -----
   touchShift = -1;
   touchPrice = 0.0;
   if(PassesMarketChecklist(signalShift, false, putReason))
   {
      if(!(rsi1 >= InpPutRsiMin && rsi1 <= InpPutRsiMax && rsi1 < rsi2))
         putReason = StringFormat("PUT RSI fora da zona (%.1f)", rsi1);
      else if(!FindPullback(false, signalShift, touchShift, touchPrice))
         putReason = "PUT sem pullback EMA21/banda";
      else if(InpRequireRejectionCandle && !IsBearishRejectionCandle(signalShift))
         putReason = "PUT sem candle de rejeicao";
      else
      {
         double distanceToSupport = DistanceToStrongLevelPrice("put",signalShift);
         if(InpEnableLevelFilter && distanceToSupport <= InpMinDistanceToLevelPrice)
            putReason = StringFormat("PUT perto de suporte (%.2f)",distanceToSupport);
         else
         {
            direction = "put";
            touchBarTime = iTime(_Symbol,_Period,touchShift);
            touchBandPrice = touchPrice;
            return(true);
         }
      }
   }

   // Preferir o motivo do lado com tendencia; senao o primeiro disponivel.
   if(StringLen(callReason) > 0 && StringFind(ToLowerText(callReason), "tendencia") < 0)
      blockReason = callReason;
   else if(StringLen(putReason) > 0 && StringFind(ToLowerText(putReason), "tendencia") < 0)
      blockReason = putReason;
   else if(StringLen(callReason) > 0)
      blockReason = callReason;
   else if(StringLen(putReason) > 0)
      blockReason = putReason;
   else
      blockReason = "Sem setup TPP5";

   RegisterBlockReason(blockReason);
   return(false);
}

void ResetScores()
{
   g_scoreSignals = 0;
   g_scoreWins = 0;
   g_scoreLosses = 0;
   g_scoreDraws = 0;
   g_opsScoreSignals = 0;
   g_opsScoreWins = 0;
   g_opsScoreLosses = 0;
   g_opsScoreDraws = 0;
   g_opsMaxLossStreak = 0;
   g_opsCurrentLossStreak = 0;
   ResetBinaryMgmtCycle();
   ResetOpsMgmtCycle();
   ArrayResize(g_binMgmtLevelCounts, 0);
   ArrayResize(g_opsMgmtLevelCounts, 0);
   ArrayResize(g_opsTpPositionIds, 0);
   ArrayResize(g_opsMgmtPositionIds, 0);
   ArrayResize(g_opsMgmtPositionStakeMoney, 0);
   ArrayResize(g_opsMgmtPositionProfitMoney, 0);
   ArrayResize(g_opsMgmtPositionLots, 0);
   ArrayResize(g_opsMgmtPositionLevels, 0);
   ArrayResize(g_opsMgmtPositionHands, 0);
   g_backtestFirstResultTs = 0;
   g_backtestLastResultTs = 0;
   ArrayResize(g_backtestDateKeys, 0);
   ArrayResize(g_backtestDateWins, 0);
   ArrayResize(g_backtestDateLosses, 0);
   ArrayResize(g_backtestDateDraws, 0);
   ArrayResize(g_backtestYearKeys, 0);
   ArrayResize(g_backtestYearWins, 0);
   ArrayResize(g_backtestYearLosses, 0);
   ArrayResize(g_backtestYearDraws, 0);
   ArrayResize(g_opsBacktestDateKeys, 0);
   ArrayResize(g_opsBacktestDateWins, 0);
   ArrayResize(g_opsBacktestDateLosses, 0);
   ArrayResize(g_opsBacktestDateDraws, 0);
   ArrayResize(g_opsBacktestYearKeys, 0);
   ArrayResize(g_opsBacktestYearWins, 0);
   ArrayResize(g_opsBacktestYearLosses, 0);
   ArrayResize(g_opsBacktestYearDraws, 0);
}

ulong NowMs()
{
   return((ulong)GetTickCount64());
}

bool ShouldRefreshUi()
{
   return(NowMs() - g_lastUiRefreshMs >= TPP5_UI_REFRESH_MS);
}

color GrayColor(int shade)
{
   int v = shade;
   if(v < 0) v = 0;
   if(v > 255) v = 255;
   return((color)((v << 16) | (v << 8) | v));
}

string ScoreLine1(int wins, int losses)
{
   return("Wins: " + IntegerToString(wins) + "   Losses: " + IntegerToString(losses));
}

string ScoreLine2(int draws, int signals)
{
   return("Draws: " + IntegerToString(draws) + "   Sinais: " + IntegerToString(signals));
}

string HitRateText(int wins, int losses)
{
   int decided = wins + losses;
   if(decided <= 0) return("0.0%");
   return(DoubleToString((100.0 * wins) / decided, 1) + "%");
}

void CreateUiLabelCorner(string objName, string text, int x, int y, int corner, color c, int fontSize)
{
   if(ObjectFind(0, objName) < 0)
      ObjectCreate(0, objName, OBJ_LABEL, 0, 0, 0);
   ObjectSetInteger(0, objName, OBJPROP_CORNER, corner);
   ObjectSetInteger(0, objName, OBJPROP_XDISTANCE, x);
   ObjectSetInteger(0, objName, OBJPROP_YDISTANCE, y);
   ObjectSetString(0, objName, OBJPROP_TEXT, text);
   ObjectSetString(0, objName, OBJPROP_FONT, "Arial");
   ObjectSetInteger(0, objName, OBJPROP_FONTSIZE, fontSize);
   ObjectSetInteger(0, objName, OBJPROP_COLOR, c);
   ObjectSetInteger(0, objName, OBJPROP_HIDDEN, false);
   ObjectSetInteger(0, objName, OBJPROP_SELECTABLE, false);
}

void CreateUiBoxCorner(string objName, int x, int y, int w, int h, int corner, color bg, color border)
{
   if(ObjectFind(0, objName) < 0)
      ObjectCreate(0, objName, OBJ_RECTANGLE_LABEL, 0, 0, 0);
   ObjectSetInteger(0, objName, OBJPROP_CORNER, corner);
   ObjectSetInteger(0, objName, OBJPROP_XDISTANCE, x);
   ObjectSetInteger(0, objName, OBJPROP_YDISTANCE, y);
   ObjectSetInteger(0, objName, OBJPROP_XSIZE, w);
   ObjectSetInteger(0, objName, OBJPROP_YSIZE, h);
   ObjectSetInteger(0, objName, OBJPROP_BGCOLOR, bg);
   ObjectSetInteger(0, objName, OBJPROP_BORDER_COLOR, border);
   ObjectSetInteger(0, objName, OBJPROP_COLOR, border);
   ObjectSetInteger(0, objName, OBJPROP_BACK, false);
   ObjectSetInteger(0, objName, OBJPROP_HIDDEN, false);
   ObjectSetInteger(0, objName, OBJPROP_SELECTABLE, false);
}

void DeleteTpp5Ui()
{
   int total = ObjectsTotal(0, 0, -1);
   for(int i = total - 1; i >= 0; i--)
   {
      string name = ObjectName(0, i, 0, -1);
      if(StringFind(name, "TPP5_UI_") == 0)
         ObjectDelete(0, name);
   }
}

bool BinaryMgmtEnabled()
{
   return(InpEnableBinarySorosGale);
}

bool OpsMgmtEnabled()
{
   return(InpEnableScalperMode && InpEnableScalperSorosGale);
}

int BinaryMgmtMaxLevels()
{
   return(MathMax(1, InpBinarySorosGaleLevels));
}

int OpsMgmtMaxLevels()
{
   return(MathMax(1, InpScalperSorosGaleLevels));
}

void ResetBinaryMgmtCycle()
{
   g_binMgmtLevel = 1;
   g_binMgmtHand = 1;
   g_binMgmtCycleHadLoss = false;
   g_binMgmtLossSumStake = 0.0;
   g_binMgmtNextStake = 0.0;
   g_binMgmtLevelBaseStake = 0.0;
}

void ResetOpsMgmtCycle()
{
   g_opsMgmtLevel = 1;
   g_opsMgmtHand = 1;
   g_opsMgmtCycleHadLoss = false;
   g_opsMgmtLossSumMoney = 0.0;
   g_opsMgmtNextRiskMoney = 0.0;
   g_opsMgmtNextLots = 0.0;
   g_opsMgmtPendingEntry = false;
   g_opsMgmtPendingStakeMoney = 0.0;
   g_opsMgmtPendingProfitMoney = 0.0;
   g_opsMgmtPendingLots = 0.0;
   g_opsMgmtPendingLevel = 1;
   g_opsMgmtPendingHand = 1;
}

void EnsureBinaryMgmtLevelCountsSize()
{
   int desired = MathMax(1, BinaryMgmtMaxLevels());
   int current = ArraySize(g_binMgmtLevelCounts);
   if(current >= desired) return;
   ArrayResize(g_binMgmtLevelCounts, desired);
   for(int i = current; i < desired; i++)
      g_binMgmtLevelCounts[i] = 0;
}

void EnsureOpsMgmtLevelCountsSize()
{
   int desired = MathMax(1, OpsMgmtMaxLevels());
   int current = ArraySize(g_opsMgmtLevelCounts);
   if(current >= desired) return;
   ArrayResize(g_opsMgmtLevelCounts, desired);
   for(int i = current; i < desired; i++)
      g_opsMgmtLevelCounts[i] = 0;
}

void RegisterBinaryMgmtLevelCount(int displayLevel)
{
   if(!BinaryMgmtEnabled()) return;
   if(InpBinarySgMode != TPP5_SG_WITH_LEVELS && InpBinarySgMode != TPP5_SG_FULL_RECOVERY)
      return;
   int levelIndex = MathMax(0, displayLevel);
   EnsureBinaryMgmtLevelCountsSize();
   if(levelIndex >= ArraySize(g_binMgmtLevelCounts)) return;
   g_binMgmtLevelCounts[levelIndex]++;
}

void RegisterOpsMgmtLevelCount(int displayLevel)
{
   if(!OpsMgmtEnabled()) return;
   if(InpOpsSgMode != TPP5_SG_WITH_LEVELS && InpOpsSgMode != TPP5_SG_FULL_RECOVERY)
      return;
   int levelIndex = MathMax(0, displayLevel);
   EnsureOpsMgmtLevelCountsSize();
   if(levelIndex >= ArraySize(g_opsMgmtLevelCounts)) return;
   g_opsMgmtLevelCounts[levelIndex]++;
}

void UpdateBinaryMgmtExtremes(int displayLevel, double stake)
{
   if(displayLevel > g_binMgmtHighestLevel)
      g_binMgmtHighestLevel = displayLevel;
}

void UpdateOpsMgmtExtremes(int displayLevel, double lots)
{
   if(displayLevel > g_opsMgmtHighestLevel)
      g_opsMgmtHighestLevel = displayLevel;
   if(lots > g_opsMgmtHighestLots)
      g_opsMgmtHighestLots = lots;
}

double BinaryPayoutRate()
{
   return(MathMax(0.0, InpBinaryPayoutPercent) / 100.0);
}

double RoundBinaryMoney(double value)
{
   return(NormalizeDouble(value, 2));
}

double BinaryHand2Stake(double hand1Stake)
{
   return(RoundBinaryMoney(MathMax(0.01, hand1Stake) * (1.0 + BinaryPayoutRate())));
}

double BinaryLevelBaseFromStake(double stakeUsed, int hand)
{
   double safeStake = MathMax(0.01, stakeUsed);
   if(hand <= 1)
      return(RoundBinaryMoney(safeStake));
   if(g_binMgmtLevelBaseStake > 0.0)
      return(RoundBinaryMoney(g_binMgmtLevelBaseStake));
   double divisor = MathMax(0.01, 1.0 + BinaryPayoutRate());
   return(RoundBinaryMoney(safeStake / divisor));
}

double BinaryNextRecoveryStake(double totalFailedStake)
{
   if(InpBinarySingleHandRecovery)
      return(RoundBinaryMoney(totalFailedStake));
   return(RoundBinaryMoney(MathMax(0.01, totalFailedStake) / 2.0));
}

double OpsNextRecoveryRiskMoney(double totalFailedRisk)
{
   if(InpScalperSingleHandRecovery)
      return(totalFailedRisk);
   return(totalFailedRisk / 2.0);
}

double CurrentBinaryStake()
{
   double baseStake = MathMax(0.01, InpBinaryBaseStake);
   if(!BinaryMgmtEnabled())
      return(RoundBinaryMoney(baseStake));
   if(g_binMgmtNextStake > 0.0)
      return(RoundBinaryMoney(g_binMgmtNextStake));
   return(RoundBinaryMoney(baseStake));
}

void AdvanceBinaryMgmtFromResult(string resultValue, double stakeUsed, double profitStake)
{
   if(!BinaryMgmtEnabled())
   {
      ResetBinaryMgmtCycle();
      return;
   }
   string resultNorm = ToLowerText(TrimText(resultValue));
   stakeUsed = MathMax(0.01, stakeUsed);
   profitStake = MathMax(0.0, profitStake);
   int displayLevel = MathMax(0, g_binMgmtLevel - 1);
   UpdateBinaryMgmtExtremes(displayLevel, stakeUsed);
   RegisterBinaryMgmtLevelCount(displayLevel);

   if(resultNorm == "win")
   {
      if(InpBinarySgMode == TPP5_SG_FULL_RECOVERY
         || InpBinarySingleHandRecovery
         || g_binMgmtHand >= 2)
      {
         ResetBinaryMgmtCycle();
      }
      else
      {
         g_binMgmtLevelBaseStake = RoundBinaryMoney(stakeUsed);
         g_binMgmtNextStake = (profitStake > 0.0
                               ? RoundBinaryMoney(stakeUsed + profitStake)
                               : BinaryHand2Stake(stakeUsed));
         g_binMgmtHand = 2;
      }
      return;
   }

   if(resultNorm == "loss")
   {
      g_binMgmtCycleHadLoss = true;
      if(InpBinarySgMode == TPP5_SG_SOROS_ONLY)
      {
         ResetBinaryMgmtCycle();
         return;
      }

      if(InpBinarySgMode == TPP5_SG_FULL_RECOVERY)
      {
         double totalFailedStake = RoundBinaryMoney(g_binMgmtLossSumStake + stakeUsed);
         g_binMgmtLossSumStake = totalFailedStake;
         if(g_binMgmtLevel < BinaryMgmtMaxLevels())
         {
            g_binMgmtLevel++;
            g_binMgmtHand = 1;
            double payout = BinaryPayoutRate();
            if(payout <= 0.0) payout = 1.0;
            g_binMgmtNextStake = RoundBinaryMoney(totalFailedStake / payout);
            g_binMgmtLevelBaseStake = g_binMgmtNextStake;
         }
         else
            ResetBinaryMgmtCycle();
         return;
      }

      double levelBaseStake = BinaryLevelBaseFromStake(stakeUsed, g_binMgmtHand);
      double totalFailedStake = RoundBinaryMoney(g_binMgmtLossSumStake + levelBaseStake);
      g_binMgmtLossSumStake = totalFailedStake;

      if(g_binMgmtLevel < BinaryMgmtMaxLevels())
      {
         g_binMgmtLevel++;
         g_binMgmtHand = 1;
         g_binMgmtNextStake = BinaryNextRecoveryStake(totalFailedStake);
         g_binMgmtLevelBaseStake = g_binMgmtNextStake;
      }
      else
         ResetBinaryMgmtCycle();
   }
}

void UpdateOpsMgmtNextLotPreview(double referenceLots, double referenceStakeMoney)
{
   g_opsMgmtNextLots = 0.0;
   if(g_opsMgmtNextRiskMoney <= 0.0 || referenceLots <= 0.0 || referenceStakeMoney <= 0.0)
      return;
   g_opsMgmtNextLots = NormalizeScalperLots(referenceLots * (g_opsMgmtNextRiskMoney / referenceStakeMoney));
}

void AdvanceOpsMgmtFromClosedTrade(string resultValue, double stakeMoney, double profitMoney, double closedLots)
{
   if(!OpsMgmtEnabled())
   {
      ResetOpsMgmtCycle();
      return;
   }
   string resultNorm = ToLowerText(TrimText(resultValue));
   stakeMoney = MathMax(0.0, stakeMoney);
   profitMoney = MathMax(0.0, profitMoney);
   closedLots = MathMax(0.0, closedLots);
   if(stakeMoney <= 0.0)
   {
      ResetOpsMgmtCycle();
      return;
   }

   if(resultNorm == "win")
   {
      if(InpOpsSgMode == TPP5_SG_FULL_RECOVERY
         || InpScalperSingleHandRecovery
         || g_opsMgmtHand >= 2)
         ResetOpsMgmtCycle();
      else
      {
         g_opsMgmtNextRiskMoney = stakeMoney + profitMoney;
         g_opsMgmtHand = 2;
         UpdateOpsMgmtNextLotPreview(closedLots, stakeMoney);
      }
      return;
   }

   if(resultNorm == "loss")
   {
      g_opsMgmtCycleHadLoss = true;
      if(InpOpsSgMode == TPP5_SG_SOROS_ONLY)
      {
         ResetOpsMgmtCycle();
         return;
      }

      if(InpOpsSgMode == TPP5_SG_FULL_RECOVERY)
      {
         double totalFailedRisk = g_opsMgmtLossSumMoney + stakeMoney;
         g_opsMgmtLossSumMoney = totalFailedRisk;
         if(g_opsMgmtLevel < OpsMgmtMaxLevels())
         {
            g_opsMgmtLevel++;
            g_opsMgmtHand = 1;
            g_opsMgmtNextRiskMoney = totalFailedRisk;
            UpdateOpsMgmtNextLotPreview(closedLots, stakeMoney);
         }
         else
            ResetOpsMgmtCycle();
         return;
      }

      double levelBaseStake = stakeMoney;
      if(!InpScalperSingleHandRecovery && g_opsMgmtHand >= 2 && profitMoney > 0.0)
      {
         double divisor = 1.0 + (profitMoney / stakeMoney);
         if(divisor < 0.01) divisor = 0.01;
         levelBaseStake = stakeMoney / divisor;
      }
      double totalFailedRisk = g_opsMgmtLossSumMoney + levelBaseStake;
      g_opsMgmtLossSumMoney = totalFailedRisk;
      if(g_opsMgmtLevel < OpsMgmtMaxLevels())
      {
         g_opsMgmtLevel++;
         g_opsMgmtHand = 1;
         g_opsMgmtNextRiskMoney = OpsNextRecoveryRiskMoney(totalFailedRisk);
         UpdateOpsMgmtNextLotPreview(closedLots, stakeMoney);
      }
      else
         ResetOpsMgmtCycle();
   }
}

string SgModeText(ENUM_TPP5_SG_MODE mode)
{
   if(mode == TPP5_SG_SOROS_ONLY)
      return("Somente Soros M1/M2");
   if(mode == TPP5_SG_FULL_RECOVERY)
      return("Recuperar tudo em 1 operacao");
   return("Com niveis M1/M2");
}

string BinaryMgmtStatusText()
{
   if(!BinaryMgmtEnabled())
      return("SG Binaria: OFF");
   string stakeText = DoubleToString(CurrentBinaryStake(), 2);
   string lossText = (g_binMgmtCycleHadLoss ? " | recuperacao" : "");
   string handMode = (InpBinarySingleHandRecovery ? " | 1 mao/nivel" : "");
   string modeText = " | " + SgModeText(InpBinarySgMode);
   if(InpBinarySgMode == TPP5_SG_SOROS_ONLY)
      return("Mao " + IntegerToString(g_binMgmtHand) + " | Stake " + stakeText + modeText);
   if(InpBinarySgMode == TPP5_SG_FULL_RECOVERY)
      return("Nivel " + IntegerToString(g_binMgmtLevel) +
             " | Stake " + stakeText + lossText +
             " | Payout " + DoubleToString(InpBinaryPayoutPercent, 0) + "%" + modeText);
   return("Nivel " + IntegerToString(g_binMgmtLevel) +
          " | Mao " + IntegerToString(g_binMgmtHand) +
          " | Stake " + stakeText + lossText + handMode + modeText);
}

string OpsMgmtStatusText()
{
   if(!OpsMgmtEnabled())
      return("SG Operacional: OFF");
   string nextLotText = (g_opsMgmtNextLots > 0.0 ? DoubleToString(g_opsMgmtNextLots, 2) : "base");
   string lossText = (g_opsMgmtCycleHadLoss ? " | recuperacao" : "");
   string handMode = (InpScalperSingleHandRecovery ? " | 1 mao/nivel" : "");
   string modeText = " | " + SgModeText(InpOpsSgMode);
   if(InpOpsSgMode == TPP5_SG_SOROS_ONLY)
      return("Mao " + IntegerToString(g_opsMgmtHand) + " | Prox lote " + nextLotText + modeText);
   if(InpOpsSgMode == TPP5_SG_FULL_RECOVERY)
      return("Nivel " + IntegerToString(g_opsMgmtLevel) +
             " | Prox lote " + nextLotText + lossText + modeText);
   return("Nivel " + IntegerToString(g_opsMgmtLevel) +
          " | Mao " + IntegerToString(g_opsMgmtHand) +
          " | Prox lote " + nextLotText + lossText + handMode + modeText);
}

string MgmtLevelSummaryText(int &counts[], int startLevel, int maxItems)
{
   int totalLevels = ArraySize(counts);
   if(startLevel < 0 || startLevel >= totalLevels || maxItems <= 0)
      return("");
   string text = "Niveis: ";
   bool hasAny = false;
   int limit = MathMin(totalLevels, startLevel + maxItems);
   for(int level = startLevel; level < limit; level++)
   {
      if(hasAny) text += " | ";
      text += "L" + IntegerToString(level) + " " + IntegerToString(counts[level]);
      hasAny = true;
   }
   return(text);
}

int MgmtSummaryRowCount(int &counts[], int itemsPerRow)
{
   int totalLevels = ArraySize(counts);
   if(totalLevels <= 0 || itemsPerRow <= 0) return(0);
   return((totalLevels + itemsPerRow - 1) / itemsPerRow);
}

string BacktestReportSafeName(string value)
{
   string out = value;
   StringReplace(out, "/", "_");
   StringReplace(out, "\\", "_");
   StringReplace(out, ":", "_");
   StringReplace(out, "*", "_");
   StringReplace(out, "?", "_");
   StringReplace(out, "\"", "_");
   StringReplace(out, "<", "_");
   StringReplace(out, ">", "_");
   StringReplace(out, "|", "_");
   StringReplace(out, " ", "_");
   return(out);
}

bool ShouldWriteBacktestReport()
{
   return(MQLInfoInteger(MQL_TESTER) != 0 && InpSaveBacktestReportTxt);
}

void BacktestAccumulateBucket(string &keys[], int &wins[], int &losses[], int &draws[], string bucketKey, string resultNorm)
{
   if(StringLen(bucketKey) == 0) return;
   int idx = ArraySize(keys);
   for(int i = 0; i < idx; i++)
   {
      if(keys[i] == bucketKey)
      {
         idx = i;
         break;
      }
   }
   if(idx >= ArraySize(keys))
   {
      ArrayResize(keys, idx + 1);
      ArrayResize(wins, idx + 1);
      ArrayResize(losses, idx + 1);
      ArrayResize(draws, idx + 1);
      keys[idx] = bucketKey;
      wins[idx] = 0;
      losses[idx] = 0;
      draws[idx] = 0;
   }
   if(resultNorm == "win") wins[idx]++;
   else if(resultNorm == "loss") losses[idx]++;
   else if(resultNorm == "draw") draws[idx]++;
}

void BacktestRegisterBinaryResult(string resultValue, datetime resultTs)
{
   if(!ShouldWriteBacktestReport()) return;
   string resultNorm = ToLowerText(TrimText(resultValue));
   if(resultNorm != "win" && resultNorm != "loss" && resultNorm != "draw") return;
   if(resultTs <= 0) return;
   if(g_backtestFirstResultTs <= 0 || resultTs < g_backtestFirstResultTs)
      g_backtestFirstResultTs = resultTs;
   if(resultTs > g_backtestLastResultTs)
      g_backtestLastResultTs = resultTs;
   MqlDateTime parts;
   TimeToStruct(resultTs, parts);
   BacktestAccumulateBucket(g_backtestDateKeys, g_backtestDateWins, g_backtestDateLosses, g_backtestDateDraws, TimeToString(resultTs, TIME_DATE), resultNorm);
   BacktestAccumulateBucket(g_backtestYearKeys, g_backtestYearWins, g_backtestYearLosses, g_backtestYearDraws, IntegerToString(parts.year), resultNorm);
   WriteBacktestReportTxt();
}

void BacktestRegisterOpsResult(string resultValue, datetime resultTs)
{
   if(!ShouldWriteBacktestReport()) return;
   string resultNorm = ToLowerText(TrimText(resultValue));
   if(resultNorm != "win" && resultNorm != "loss" && resultNorm != "draw") return;
   if(resultTs <= 0) return;
   MqlDateTime parts;
   TimeToStruct(resultTs, parts);
   BacktestAccumulateBucket(g_opsBacktestDateKeys, g_opsBacktestDateWins, g_opsBacktestDateLosses, g_opsBacktestDateDraws, TimeToString(resultTs, TIME_DATE), resultNorm);
   BacktestAccumulateBucket(g_opsBacktestYearKeys, g_opsBacktestYearWins, g_opsBacktestYearLosses, g_opsBacktestYearDraws, IntegerToString(parts.year), resultNorm);
}

string BacktestReportFileName()
{
   string sym = BacktestReportSafeName(_Symbol);
   string tf = BacktestReportSafeName(GetTimeframeString());
   string started = (g_backtestFirstResultTs > 0 ? TimeToString(g_backtestFirstResultTs, TIME_DATE) : "sem_dados");
   started = BacktestReportSafeName(started);
   return("tpp5_backtest_report_mt5_" + sym + "_" + tf + "_" + started + ".txt");
}

void WriteBacktestReportTxt()
{
   if(!ShouldWriteBacktestReport()) return;
   int handle = FileOpen(BacktestReportFileName(), FILE_WRITE | FILE_TXT | FILE_ANSI | FILE_COMMON);
   if(handle == INVALID_HANDLE)
   {
      Print("TPP5 backtest: falha ao abrir relatorio erro=", IntegerToString(GetLastError()));
      return;
   }
   string firstDate = (g_backtestFirstResultTs > 0 ? TimeToString(g_backtestFirstResultTs, TIME_DATE) : "-");
   string lastDate = (g_backtestLastResultTs > 0 ? TimeToString(g_backtestLastResultTs, TIME_DATE) : "-");
   FileWrite(handle, "RELATORIO DE BACKTEST - TPP5 INSTITUCIONAL MT5");
   FileWrite(handle, "Ativo: " + _Symbol);
   FileWrite(handle, "Timeframe: " + GetTimeframeString());
   FileWrite(handle, "Fonte: " + InpSignalFonte);
   FileWrite(handle, "Periodo analisado: " + firstDate + " ate " + lastDate);
   FileWrite(handle, "");
   FileWrite(handle, "RESUMO OPCOES BINARIAS");
   FileWrite(handle, "Wins: " + IntegerToString(g_scoreWins));
   FileWrite(handle, "Losses: " + IntegerToString(g_scoreLosses));
   FileWrite(handle, "Draws: " + IntegerToString(g_scoreDraws));
   FileWrite(handle, "Sinais: " + IntegerToString(g_scoreSignals));
   FileWrite(handle, "Assertividade: " + HitRateText(g_scoreWins, g_scoreLosses));
   FileWrite(handle, "Gestao Soros/Gale binaria: " + string(InpEnableBinarySorosGale ? "ON" : "OFF"));
   FileWrite(handle, "Modo SG binaria: " + SgModeText(InpBinarySgMode));
   FileWrite(handle, "Payout SG (%): " + DoubleToString(InpBinaryPayoutPercent, 2));
   FileWrite(handle, "Recuperacao binaria em uma mao: " + string(InpBinarySingleHandRecovery ? "ON" : "OFF"));
   FileWrite(handle, "");
   FileWrite(handle, "DIAGNOSTICO DE BLOQUEIOS");
   FileWrite(handle, "Avaliados: " + IntegerToString(g_diagEvaluated));
   FileWrite(handle, "Tendencia: " + IntegerToString(g_diagTrend));
   FileWrite(handle, "Slope EMA: " + IntegerToString(g_diagSlope));
   FileWrite(handle, "Bollinger: " + IntegerToString(g_diagBands));
   FileWrite(handle, "ATR: " + IntegerToString(g_diagAtr));
   FileWrite(handle, "RSI: " + IntegerToString(g_diagRsi));
   FileWrite(handle, "Pullback: " + IntegerToString(g_diagPullback));
   FileWrite(handle, "Candle: " + IntegerToString(g_diagCandle));
   FileWrite(handle, "Nivel S/R: " + IntegerToString(g_diagLevel));
   FileWrite(handle, "Outros: " + IntegerToString(g_diagOther));
   FileWrite(handle, "");
   FileWrite(handle, "RESUMO OPERACIONAL TP/SL");
   FileWrite(handle, "Wins: " + IntegerToString(g_opsScoreWins));
   FileWrite(handle, "Losses: " + IntegerToString(g_opsScoreLosses));
   FileWrite(handle, "Draws: " + IntegerToString(g_opsScoreDraws));
   FileWrite(handle, "Operacoes: " + IntegerToString(g_opsScoreSignals));
   FileWrite(handle, "Max loss seq.: " + IntegerToString(g_opsMaxLossStreak));
   FileWrite(handle, "Assertividade: " + HitRateText(g_opsScoreWins, g_opsScoreLosses));
   FileWrite(handle, "Modo operacional: " + string(InpEnableScalperMode ? "ON" : "OFF"));
   FileWrite(handle, "Gestao Soros/Gale operacional: " + string(InpEnableScalperSorosGale ? "ON" : "OFF"));
   FileWrite(handle, "Modo SG operacional: " + SgModeText(InpOpsSgMode));
   FileWrite(handle, "Recuperacao operacional em uma mao: " + string(InpScalperSingleHandRecovery ? "ON" : "OFF"));
   FileWrite(handle, "Nivel SG ops: " + IntegerToString(g_opsMgmtLevel) + " | Mao: " + IntegerToString(g_opsMgmtHand));
   FileWrite(handle, "Proximo lote SG ops: " + DoubleToString(g_opsMgmtNextLots, 2));
   FileWrite(handle, "");
   FileWrite(handle, "POR ANO - OPCOES BINARIAS");
   FileWrite(handle, "Ano | Wins | Losses | Draws | Hit");
   for(int y = 0; y < ArraySize(g_backtestYearKeys); y++)
   {
      FileWrite(handle, g_backtestYearKeys[y] + " | " +
                IntegerToString(g_backtestYearWins[y]) + " | " +
                IntegerToString(g_backtestYearLosses[y]) + " | " +
                IntegerToString(g_backtestYearDraws[y]) + " | " +
                HitRateText(g_backtestYearWins[y], g_backtestYearLosses[y]));
   }
   FileWrite(handle, "");
   FileWrite(handle, "POR ANO - OPERACIONAL TP/SL");
   FileWrite(handle, "Ano | Wins | Losses | Draws | Hit");
   for(int oy = 0; oy < ArraySize(g_opsBacktestYearKeys); oy++)
   {
      FileWrite(handle, g_opsBacktestYearKeys[oy] + " | " +
                IntegerToString(g_opsBacktestYearWins[oy]) + " | " +
                IntegerToString(g_opsBacktestYearLosses[oy]) + " | " +
                IntegerToString(g_opsBacktestYearDraws[oy]) + " | " +
                HitRateText(g_opsBacktestYearWins[oy], g_opsBacktestYearLosses[oy]));
   }
   FileClose(handle);
}

string BacktestUiSummaryText()
{
   if(MQLInfoInteger(MQL_TESTER) == 0)
      return("");
   string firstDate = (g_backtestFirstResultTs > 0 ? TimeToString(g_backtestFirstResultTs, TIME_DATE) : "-");
   string lastDate = (g_backtestLastResultTs > 0 ? TimeToString(g_backtestLastResultTs, TIME_DATE) : "-");
   return("Periodo: " + firstDate + " -> " + lastDate +
          " | Bin: " + HitRateText(g_scoreWins, g_scoreLosses) +
          " | Ops: " + HitRateText(g_opsScoreWins, g_opsScoreLosses));
}

void RefreshChartUi()
{
   if(!InpEnableScorePanel)
   {
      DeleteTpp5Ui();
      Comment("");
      return;
   }

   int leftX = InpUiAnchorX;
   int leftY = InpUiAnchorY;
   int leftW = 300;
   int rightX = 150;
   int rightY = 12;
   int rightW = 340;

   CreateUiLabelCorner("TPP5_UI_TITLE", "TPP5 INSTITUCIONAL | " + _Symbol + " " + GetTimeframeString(),
                       leftX, leftY, InpUiCorner, clrWhite, 10);

   int binaryY = leftY + 18;
   int binaryH = 50;
   CreateUiBoxCorner("TPP5_UI_BINARY_BOX", leftX - 4, binaryY - 2, leftW, binaryH, InpUiCorner, GrayColor(20), clrDimGray);
   CreateUiLabelCorner("TPP5_UI_BINARY_TITLE", "Placar - Opcoes Binarias", leftX + 4, binaryY + 2, InpUiCorner, clrWhite, 9);
   CreateUiLabelCorner("TPP5_UI_BINARY_L1", ScoreLine1(g_scoreWins, g_scoreLosses), leftX + 8, binaryY + 18, InpUiCorner, clrWhite, 9);
   CreateUiLabelCorner("TPP5_UI_BINARY_L2", ScoreLine2(g_scoreDraws, g_scoreSignals) + "   Hit: " + HitRateText(g_scoreWins, g_scoreLosses),
                       leftX + 8, binaryY + 32, InpUiCorner, clrGainsboro, 9);

   int binSgRows = (BinaryMgmtEnabled()
                    && (InpBinarySgMode == TPP5_SG_WITH_LEVELS || InpBinarySgMode == TPP5_SG_FULL_RECOVERY)
                    ? MathMax(1, MgmtSummaryRowCount(g_binMgmtLevelCounts, 4)) : 0);
   int binSgH = 66 + (binSgRows * 12);
   int binSgY = binaryY + binaryH + 6;
   CreateUiBoxCorner("TPP5_UI_BINARY_SG_BOX", leftX - 4, binSgY - 2, leftW, binSgH, InpUiCorner, GrayColor(24), clrSlateGray);
   CreateUiLabelCorner("TPP5_UI_BINARY_SG_TITLE", "Gestao Soros/Gale - Binaria", leftX + 4, binSgY + 2, InpUiCorner, clrWhite, 9);
   CreateUiLabelCorner("TPP5_UI_BINARY_SG_L1", BinaryMgmtStatusText(), leftX + 8, binSgY + 18, InpUiCorner, clrKhaki, 8);
   CreateUiLabelCorner("TPP5_UI_BINARY_SG_L2", SgModeText(InpBinarySgMode), leftX + 8, binSgY + 32, InpUiCorner, clrLightSkyBlue, 8);
   CreateUiLabelCorner("TPP5_UI_BINARY_SG_L3", "Topo nivel: L" + IntegerToString(g_binMgmtHighestLevel), leftX + 8, binSgY + 46, InpUiCorner, clrSilver, 8);
   for(int row = 0; row < binSgRows && row < 16; row++)
   {
      CreateUiLabelCorner("TPP5_UI_BINARY_SG_R" + IntegerToString(row),
                          MgmtLevelSummaryText(g_binMgmtLevelCounts, row * 4, 4),
                          leftX + 8, binSgY + 58 + (row * 12), InpUiCorner, clrPaleGreen, 8);
   }
   for(int clearRow = binSgRows; clearRow < 16; clearRow++)
      ObjectDelete(0, "TPP5_UI_BINARY_SG_R" + IntegerToString(clearRow));

   int statusY = binSgY + binSgH + 6;
   int statusH = 46;
   CreateUiBoxCorner("TPP5_UI_STATUS_BOX", leftX - 4, statusY - 2, leftW, statusH, InpUiCorner, GrayColor(18), clrDimGray);
   CreateUiLabelCorner("TPP5_UI_STATUS_L1", "Status: " + g_lastStatus, leftX + 4, statusY + 4, InpUiCorner, clrSilver, 8);
   CreateUiLabelCorner("TPP5_UI_STATUS_L2", "Pendencia: " + string(g_pendingActive ? "SIM" : "NAO"), leftX + 4, statusY + 18, InpUiCorner, clrSilver, 8);
   CreateUiLabelCorner("TPP5_UI_STATUS_L3", "Bloqueio: " + g_lastBlockReason, leftX + 4, statusY + 32, InpUiCorner, clrSilver, 8);

   int backtestY = statusY + statusH + 6;
   if(MQLInfoInteger(MQL_TESTER) != 0)
   {
      int backtestH = 50;
      CreateUiBoxCorner("TPP5_UI_BACKTEST_BOX", leftX - 4, backtestY - 2, leftW, backtestH, InpUiCorner, GrayColor(16), clrDarkGoldenrod);
      CreateUiLabelCorner("TPP5_UI_BACKTEST_TITLE", "Relatorio Backtest", leftX + 4, backtestY + 2, InpUiCorner, clrWhite, 9);
      CreateUiLabelCorner("TPP5_UI_BACKTEST_L1", BacktestUiSummaryText(), leftX + 8, backtestY + 18, InpUiCorner, clrWheat, 8);
      CreateUiLabelCorner("TPP5_UI_BACKTEST_L2", "Arquivo: " + BacktestReportFileName(), leftX + 8, backtestY + 32, InpUiCorner, clrWheat, 8);
   }
   else
   {
      ObjectDelete(0, "TPP5_UI_BACKTEST_BOX");
      ObjectDelete(0, "TPP5_UI_BACKTEST_TITLE");
      ObjectDelete(0, "TPP5_UI_BACKTEST_L1");
      ObjectDelete(0, "TPP5_UI_BACKTEST_L2");
   }

   int opsSgRows = (OpsMgmtEnabled()
                    && (InpOpsSgMode == TPP5_SG_WITH_LEVELS || InpOpsSgMode == TPP5_SG_FULL_RECOVERY)
                    ? MathMax(1, MgmtSummaryRowCount(g_opsMgmtLevelCounts, 4)) : 0);
   int opsH = 92 + (opsSgRows * 12);
   CreateUiBoxCorner("TPP5_UI_OPS_BOX", rightX, rightY, rightW, opsH, CORNER_RIGHT_UPPER, GrayColor(20), clrDimGray);
   CreateUiLabelCorner("TPP5_UI_OPS_TITLE", "Placar - Operacional TP/SL", rightX + 6, rightY + 2, CORNER_RIGHT_UPPER, clrWhite, 9);
   CreateUiLabelCorner("TPP5_UI_OPS_L1", ScoreLine1(g_opsScoreWins, g_opsScoreLosses), rightX + 10, rightY + 18, CORNER_RIGHT_UPPER, clrWhite, 9);
   CreateUiLabelCorner("TPP5_UI_OPS_L2", ScoreLine2(g_opsScoreDraws, g_opsScoreSignals) + "   Hit: " + HitRateText(g_opsScoreWins, g_opsScoreLosses),
                       rightX + 10, rightY + 32, CORNER_RIGHT_UPPER, clrGainsboro, 9);
   CreateUiLabelCorner("TPP5_UI_OPS_L3", "Max loss seq.: " + IntegerToString(g_opsMaxLossStreak), rightX + 10, rightY + 46, CORNER_RIGHT_UPPER, clrOrange, 9);
   CreateUiLabelCorner("TPP5_UI_OPS_L4", OpsMgmtStatusText(), rightX + 10, rightY + 60, CORNER_RIGHT_UPPER, clrKhaki, 8);
   for(int opsRow = 0; opsRow < opsSgRows && opsRow < 16; opsRow++)
   {
      CreateUiLabelCorner("TPP5_UI_OPS_SG_R" + IntegerToString(opsRow),
                          MgmtLevelSummaryText(g_opsMgmtLevelCounts, opsRow * 4, 4),
                          rightX + 10, rightY + 74 + (opsRow * 12), CORNER_RIGHT_UPPER, clrPaleGreen, 8);
   }
   for(int clearOpsRow = opsSgRows; clearOpsRow < 16; clearOpsRow++)
      ObjectDelete(0, "TPP5_UI_OPS_SG_R" + IntegerToString(clearOpsRow));
   CreateUiLabelCorner("TPP5_UI_OPS_INFO",
                       "Modo: " + string(InpEnableScalperMode ? "ON" : "OFF") +
                       " | TP " + IntegerToString(MathMax(1, InpScalperTakeProfitPoints)) +
                       " | SL " + IntegerToString(MathMax(1, InpScalperStopLossPoints)) +
                       " | SG " + string(InpEnableScalperSorosGale ? "ON" : "OFF"),
                       rightX + 10, rightY + 74 + (opsSgRows * 12), CORNER_RIGHT_UPPER, clrSilver, 8);

   int opsSgY = rightY + opsH + 6;
   int opsSgBoxH = 66;
   CreateUiBoxCorner("TPP5_UI_OPS_SG_BOX", rightX, opsSgY, rightW, opsSgBoxH, CORNER_RIGHT_UPPER, GrayColor(24), clrSlateGray);
   CreateUiLabelCorner("TPP5_UI_OPS_SG_TITLE", "Gestao Soros/Gale - Operacional", rightX + 6, opsSgY + 2, CORNER_RIGHT_UPPER, clrWhite, 9);
   CreateUiLabelCorner("TPP5_UI_OPS_SG_L1", SgModeText(InpOpsSgMode), rightX + 10, opsSgY + 18, CORNER_RIGHT_UPPER, clrLightSkyBlue, 8);
   CreateUiLabelCorner("TPP5_UI_OPS_SG_L2", "Topo nivel: L" + IntegerToString(g_opsMgmtHighestLevel) +
                       " | Maior lote: " + DoubleToString(g_opsMgmtHighestLots, 2),
                       rightX + 10, opsSgY + 32, CORNER_RIGHT_UPPER, clrPaleGreen, 8);
   CreateUiLabelCorner("TPP5_UI_OPS_SG_L3", "Prox lote: " + (g_opsMgmtNextLots > 0.0 ? DoubleToString(g_opsMgmtNextLots, 2) : "base"),
                       rightX + 10, opsSgY + 46, CORNER_RIGHT_UPPER, clrPaleGreen, 8);

   Comment("");
   g_lastUiRefreshMs = NowMs();
   ChartRedraw(0);
}

double ScalperPointValue()
{
   double pointValue = (g_point > 0.0 ? g_point : _Point);
   if(pointValue <= 0.0) return(_Point);
   long digitsLong = _Digits;
   SymbolInfoInteger(_Symbol, SYMBOL_DIGITS, digitsLong);
   int digitsLocal = (int)digitsLong;
   if(digitsLocal == 3 || digitsLocal == 5)
      return(pointValue * 10.0);
   return(pointValue);
}

double ScalperUsdToAccountMoney(double usdAmount)
{
   double value = MathMax(0.0, usdAmount);
   string accountCurrency = ToUpperText(AccountInfoString(ACCOUNT_CURRENCY));
   if(accountCurrency == "USC" || accountCurrency == "USCENT" || accountCurrency == "CENT")
      return(value * 100.0);
   return(value);
}

double ScalperMoneyPerPointPerLot(bool forProfit)
{
   double tickSize = 0.0;
   if(!SymbolInfoDouble(_Symbol, SYMBOL_TRADE_TICK_SIZE, tickSize) || tickSize <= 0.0)
      return(0.0);
   double tickValue = 0.0;
   if(forProfit)
      SymbolInfoDouble(_Symbol, SYMBOL_TRADE_TICK_VALUE_PROFIT, tickValue);
   else
      SymbolInfoDouble(_Symbol, SYMBOL_TRADE_TICK_VALUE_LOSS, tickValue);
   if(tickValue <= 0.0)
      SymbolInfoDouble(_Symbol, SYMBOL_TRADE_TICK_VALUE, tickValue);
   if(tickValue <= 0.0) return(0.0);
   double pointValue = ScalperPointValue();
   if(pointValue <= 0.0) return(0.0);
   return((pointValue / tickSize) * tickValue);
}

int VolumeDigitsFromStep(double step)
{
   int digits = 0;
   double scaled = step;
   while(digits < 8 && MathAbs(scaled - MathRound(scaled)) > 0.0000001)
   {
      scaled *= 10.0;
      digits++;
   }
   return(digits);
}

double NormalizeScalperLots(double requestedLots)
{
   double minLot = 0.01, maxLot = requestedLots, stepLot = 0.01;
   SymbolInfoDouble(_Symbol, SYMBOL_VOLUME_MIN, minLot);
   SymbolInfoDouble(_Symbol, SYMBOL_VOLUME_MAX, maxLot);
   SymbolInfoDouble(_Symbol, SYMBOL_VOLUME_STEP, stepLot);
   if(stepLot <= 0.0) stepLot = 0.01;
   if(maxLot <= 0.0) maxLot = MathMax(minLot, requestedLots);
   double lots = requestedLots;
   if(lots < minLot) lots = minLot;
   if(lots > maxLot) lots = maxLot;
   double steps = MathFloor(((lots - minLot) / stepLot) + 0.0000001);
   lots = minLot + (steps * stepLot);
   return(NormalizeDouble(lots, VolumeDigitsFromStep(stepLot)));
}

string ResolveScalperTradeDirection(string direction)
{
   string dir = NormalizeDirection(direction);
   if(!InpScalperInvertDirection) return(dir);
   if(dir == "call") return("put");
   if(dir == "put") return("call");
   return(dir);
}

double EntryPriceForDirection(string direction)
{
   string dir = NormalizeDirection(direction);
   MqlTick tick;
   if(dir == "call")
   {
      double askNow = SymbolInfoDouble(_Symbol, SYMBOL_ASK);
      if(askNow <= 0.0 && SymbolInfoTick(_Symbol, tick))
         askNow = tick.ask;
      return(askNow);
   }
   double bidNow = SymbolInfoDouble(_Symbol, SYMBOL_BID);
   if(bidNow <= 0.0 && SymbolInfoTick(_Symbol, tick))
      bidNow = tick.bid;
   return(bidNow);
}

bool EnsureAtrHandle()
{
   return(EnsureHandles());
}

void ResolveScalperRiskPoints(int atrShift, int minStopPoints, int &tpPoints, int &slPoints, bool &atrTpApplied, bool &atrSlApplied)
{
   tpPoints = MathMax(MathMax(1, InpScalperTakeProfitPoints), minStopPoints);
   slPoints = MathMax(MathMax(1, InpScalperStopLossPoints), minStopPoints);
   atrTpApplied = false;
   atrSlApplied = false;
   if((!InpScalperUseAtrTakeProfit && !InpScalperUseAtrStopLoss) || atrShift < 0)
      return;
   if(!EnsureAtrHandle()) return;
   double pointValue = ScalperPointValue();
   if(pointValue <= 0.0) return;
   double atrBuf[];
   ArraySetAsSeries(atrBuf, true);
   if(CopyBuffer(g_atrHandle, 0, atrShift, 1, atrBuf) != 1) return;
   double atrValue = atrBuf[0];
   if(atrValue <= 0.0) return;
   if(InpScalperUseAtrTakeProfit && InpScalperAtrTakeProfitMultiplier > 0.0)
   {
      int atrTpPoints = (int)MathCeil((atrValue * InpScalperAtrTakeProfitMultiplier) / pointValue);
      if(atrTpPoints > 0)
      {
         tpPoints = MathMax(MathMax(1, atrTpPoints), minStopPoints);
         atrTpApplied = true;
      }
   }
   if(InpScalperUseAtrStopLoss && InpScalperAtrStopLossMultiplier > 0.0)
   {
      int atrSlPoints = (int)MathCeil((atrValue * InpScalperAtrStopLossMultiplier) / pointValue);
      if(atrSlPoints > 0)
      {
         slPoints = MathMax(MathMax(1, atrSlPoints), minStopPoints);
         atrSlApplied = true;
      }
   }
}

bool ResolveScalperAutoLots(int tpPoints, int slPoints, double &volume, double &expectedTpMoney, double &expectedSlMoney)
{
   expectedTpMoney = 0.0;
   expectedSlMoney = 0.0;
   double profitPerPointLot = ScalperMoneyPerPointPerLot(true);
   double lossPerPointLot = ScalperMoneyPerPointPerLot(false);

   if(InpScalperAutoLotByMoney)
   {
      double targetLossMoney = ScalperUsdToAccountMoney(InpScalperStopLossUsd);
      volume = NormalizeScalperLots(InpScalperLots);
      if(targetLossMoney > 0.0 && slPoints > 0 && lossPerPointLot > 0.0)
      {
         double autoLots = NormalizeScalperLots(targetLossMoney / (slPoints * lossPerPointLot));
         if(autoLots > 0.0)
            volume = autoLots;
      }
   }
   else
   {
      volume = NormalizeScalperLots(InpScalperLots);
   }

   if(tpPoints > 0 && profitPerPointLot > 0.0)
      expectedTpMoney = tpPoints * profitPerPointLot * volume;
   if(slPoints > 0 && lossPerPointLot > 0.0)
      expectedSlMoney = slPoints * lossPerPointLot * volume;

   if(!OpsMgmtEnabled())
   {
      g_opsMgmtNextLots = volume;
      return(true);
   }

   if(g_opsMgmtNextRiskMoney <= 0.0)
   {
      g_opsMgmtNextLots = volume;
      return(true);
   }

   if(InpOpsSgMode == TPP5_SG_FULL_RECOVERY)
   {
      if(tpPoints > 0 && profitPerPointLot > 0.0)
      {
         volume = NormalizeScalperLots(g_opsMgmtNextRiskMoney / (tpPoints * profitPerPointLot));
         expectedTpMoney = tpPoints * profitPerPointLot * volume;
         expectedSlMoney = (slPoints > 0 && lossPerPointLot > 0.0 ? slPoints * lossPerPointLot * volume : 0.0);
         g_opsMgmtNextLots = volume;
         if(InpEnableLog)
            Print("TPP5 lote FULL_RECOVERY: recuperar=", DoubleToString(g_opsMgmtNextRiskMoney, 2),
                  " volume=", DoubleToString(volume, 2), " TP_pts=", IntegerToString(tpPoints));
         return(true);
      }
   }

   double lossMoneyPerLot = slPoints * lossPerPointLot;
   if(lossMoneyPerLot <= 0.0)
   {
      g_opsMgmtNextLots = volume;
      return(true);
   }
   volume = NormalizeScalperLots(g_opsMgmtNextRiskMoney / lossMoneyPerLot);
   expectedTpMoney = (tpPoints > 0 && profitPerPointLot > 0.0 ? tpPoints * profitPerPointLot * volume : 0.0);
   expectedSlMoney = slPoints * lossPerPointLot * volume;
   g_opsMgmtNextLots = volume;
   return(true);
}

string ResolveSameBarScalperHit(bool isCall, double barOpen, double barClose, double tpPrice, double slPrice)
{
   double distTp = MathAbs(tpPrice - barOpen);
   double distSl = MathAbs(barOpen - slPrice);
   if(distTp + 0.0000001 < distSl) return("win");
   if(distSl + 0.0000001 < distTp) return("loss");
   if(barClose >= barOpen) return(isCall ? "loss" : "win");
   return(isCall ? "win" : "loss");
}

bool ResolveHistoricalScalperResult(string direction, int signalShift, string &resultValue, double &stakeMoney, double &profitMoney, double &closedLots)
{
   resultValue = "";
   stakeMoney = 0.0;
   profitMoney = 0.0;
   closedLots = 0.0;
   if(!InpEnableScalperMode) return(false);
   string dir = ResolveScalperTradeDirection(direction);
   if(dir == "unknown") return(false);
   int entryShift = signalShift - 1;
   if(entryShift < 0) return(false);
   double entryPrice = iOpen(_Symbol, _Period, entryShift);
   if(entryPrice <= 0.0) return(false);
   double pointValue = ScalperPointValue();
   int tpPoints = 0, slPoints = 0;
   bool atrTpApplied = false, atrSlApplied = false;
   ResolveScalperRiskPoints(entryShift, 0, tpPoints, slPoints, atrTpApplied, atrSlApplied);
   ResolveScalperAutoLots(tpPoints, slPoints, closedLots, profitMoney, stakeMoney);
   if(closedLots <= 0.0 || stakeMoney <= 0.0) return(false);
   profitMoney = (tpPoints > 0 ? tpPoints * ScalperMoneyPerPointPerLot(true) * closedLots : 0.0);
   double tpPrice = 0.0, slPrice = 0.0;
   bool isCall = (dir == "call");
   if(isCall)
   {
      tpPrice = entryPrice + (tpPoints * pointValue);
      slPrice = entryPrice - (slPoints * pointValue);
   }
   else
   {
      tpPrice = entryPrice - (tpPoints * pointValue);
      slPrice = entryPrice + (slPoints * pointValue);
   }
   for(int shift = entryShift; shift >= 0; shift--)
   {
      double high = iHigh(_Symbol, _Period, shift);
      double low = iLow(_Symbol, _Period, shift);
      bool hitTp = (isCall ? (high >= tpPrice) : (low <= tpPrice));
      bool hitSl = (isCall ? (low <= slPrice) : (high >= slPrice));
      if(!hitTp && !hitSl) continue;
      if(hitTp && !hitSl) { resultValue = "win"; return(true); }
      if(hitSl && !hitTp) { resultValue = "loss"; return(true); }
      resultValue = ResolveSameBarScalperHit(isCall, iOpen(_Symbol, _Period, shift), iClose(_Symbol, _Period, shift), tpPrice, slPrice);
      return(true);
   }
   return(false);
}

void AccumulateOpsScore(string resultNorm, datetime resultTs = 0)
{
   g_opsScoreSignals++;
   if(resultNorm == "win") g_opsScoreWins++;
   else if(resultNorm == "loss") g_opsScoreLosses++;
   else g_opsScoreDraws++;
   if(resultNorm == "loss")
   {
      g_opsCurrentLossStreak++;
      if(g_opsCurrentLossStreak > g_opsMaxLossStreak)
         g_opsMaxLossStreak = g_opsCurrentLossStreak;
   }
   else
      g_opsCurrentLossStreak = 0;
   BacktestRegisterOpsResult(resultNorm, resultTs);
}

void ApplyResultToOpsScores(string resultValue, datetime resultTs = 0)
{
   string resultNorm = ToLowerText(TrimText(resultValue));
   if(resultNorm != "win" && resultNorm != "loss" && resultNorm != "draw") return;
   AccumulateOpsScore(resultNorm, resultTs);
   WriteBacktestReportTxt();
}

void SetOpsMgmtPendingEntry(double stakeMoney, double profitMoney, double lots, int level, int hand)
{
   g_opsMgmtPendingEntry = true;
   g_opsMgmtPendingStakeMoney = MathMax(0.0, stakeMoney);
   g_opsMgmtPendingProfitMoney = MathMax(0.0, profitMoney);
   g_opsMgmtPendingLots = MathMax(0.0, lots);
   g_opsMgmtPendingLevel = MathMax(1, level);
   g_opsMgmtPendingHand = MathMax(1, hand);
   UpdateOpsMgmtExtremes(MathMax(0, level - 1), lots);
}

void RegisterOpsMgmtTrackedPosition(ulong positionId)
{
   if(positionId == 0 || !OpsMgmtEnabled() || !g_opsMgmtPendingEntry) return;
   int count = ArraySize(g_opsMgmtPositionIds);
   ArrayResize(g_opsMgmtPositionIds, count + 1);
   ArrayResize(g_opsMgmtPositionStakeMoney, count + 1);
   ArrayResize(g_opsMgmtPositionProfitMoney, count + 1);
   ArrayResize(g_opsMgmtPositionLots, count + 1);
   ArrayResize(g_opsMgmtPositionLevels, count + 1);
   ArrayResize(g_opsMgmtPositionHands, count + 1);
   g_opsMgmtPositionIds[count] = positionId;
   g_opsMgmtPositionStakeMoney[count] = g_opsMgmtPendingStakeMoney;
   g_opsMgmtPositionProfitMoney[count] = g_opsMgmtPendingProfitMoney;
   g_opsMgmtPositionLots[count] = g_opsMgmtPendingLots;
   g_opsMgmtPositionLevels[count] = g_opsMgmtPendingLevel;
   g_opsMgmtPositionHands[count] = g_opsMgmtPendingHand;
   g_opsMgmtPendingEntry = false;
}

bool ConsumeOpsMgmtTrackedPosition(ulong positionId, double &stakeMoney, double &profitMoney, double &lots, int &level, int &hand)
{
   stakeMoney = 0.0; profitMoney = 0.0; lots = 0.0; level = 1; hand = 1;
   if(positionId == 0) return(false);
   int count = ArraySize(g_opsMgmtPositionIds);
   for(int i = 0; i < count; i++)
   {
      if(g_opsMgmtPositionIds[i] != positionId) continue;
      stakeMoney = g_opsMgmtPositionStakeMoney[i];
      profitMoney = g_opsMgmtPositionProfitMoney[i];
      lots = g_opsMgmtPositionLots[i];
      level = g_opsMgmtPositionLevels[i];
      hand = g_opsMgmtPositionHands[i];
      for(int j = i; j < count - 1; j++)
      {
         g_opsMgmtPositionIds[j] = g_opsMgmtPositionIds[j + 1];
         g_opsMgmtPositionStakeMoney[j] = g_opsMgmtPositionStakeMoney[j + 1];
         g_opsMgmtPositionProfitMoney[j] = g_opsMgmtPositionProfitMoney[j + 1];
         g_opsMgmtPositionLots[j] = g_opsMgmtPositionLots[j + 1];
         g_opsMgmtPositionLevels[j] = g_opsMgmtPositionLevels[j + 1];
         g_opsMgmtPositionHands[j] = g_opsMgmtPositionHands[j + 1];
      }
      ArrayResize(g_opsMgmtPositionIds, count - 1);
      ArrayResize(g_opsMgmtPositionStakeMoney, count - 1);
      ArrayResize(g_opsMgmtPositionProfitMoney, count - 1);
      ArrayResize(g_opsMgmtPositionLots, count - 1);
      ArrayResize(g_opsMgmtPositionLevels, count - 1);
      ArrayResize(g_opsMgmtPositionHands, count - 1);
      return(true);
   }
   return(false);
}

void TrackOpsTpPosition(ulong positionId)
{
   if(positionId == 0) return;
   int count = ArraySize(g_opsTpPositionIds);
   for(int i = 0; i < count; i++)
      if(g_opsTpPositionIds[i] == positionId) return;
   ArrayResize(g_opsTpPositionIds, count + 1);
   g_opsTpPositionIds[count] = positionId;
}

bool ConsumeTrackedOpsTpPosition(ulong positionId)
{
   int count = ArraySize(g_opsTpPositionIds);
   for(int i = 0; i < count; i++)
   {
      if(g_opsTpPositionIds[i] != positionId) continue;
      for(int j = i; j < count - 1; j++)
         g_opsTpPositionIds[j] = g_opsTpPositionIds[j + 1];
      ArrayResize(g_opsTpPositionIds, count - 1);
      return(true);
   }
   return(false);
}

bool CloseOpenOpsPositions(string desiredDir, string signalKey)
{
   ulong tickets[];
   int count = 0;
   for(int i = PositionsTotal() - 1; i >= 0; i--)
   {
      ulong ticket = PositionGetTicket(i);
      if(ticket == 0 || !PositionSelectByTicket(ticket)) continue;
      if(PositionGetString(POSITION_SYMBOL) != _Symbol) continue;
      if((long)PositionGetInteger(POSITION_MAGIC) != TPP5_SCALPER_MAGIC) continue;
      ArrayResize(tickets, count + 1);
      tickets[count] = ticket;
      count++;
   }
   if(count <= 0) return(true);
   g_trade.SetExpertMagicNumber(TPP5_SCALPER_MAGIC);
   g_trade.SetDeviationInPoints(20);
   g_trade.SetTypeFillingBySymbol(_Symbol);
   for(int i = 0; i < count; i++)
   {
      if(!g_trade.PositionClose(tickets[i]))
         return(false);
   }
   return(true);
}

bool TryOpenScalperTrade(string direction, string signalKey)
{
   if(!InpEnableScalperMode) return(false);
   string signalDir = NormalizeDirection(direction);
   if(signalDir == "unknown") return(false);
   string dir = ResolveScalperTradeDirection(direction);
   bool hasOpsPosition = false;
   bool hasSameDirection = false;
   bool hasOppositeDirection = false;
   for(int i = PositionsTotal() - 1; i >= 0; i--)
   {
      ulong ticket = PositionGetTicket(i);
      if(ticket == 0 || !PositionSelectByTicket(ticket)) continue;
      if(PositionGetString(POSITION_SYMBOL) != _Symbol) continue;
      if((long)PositionGetInteger(POSITION_MAGIC) != TPP5_SCALPER_MAGIC) continue;
      hasOpsPosition = true;
      ENUM_POSITION_TYPE posType = (ENUM_POSITION_TYPE)PositionGetInteger(POSITION_TYPE);
      string posDir = (posType == POSITION_TYPE_BUY ? "call" : "put");
      if(posDir == dir) hasSameDirection = true;
      else hasOppositeDirection = true;
   }
   if(OpsMgmtEnabled() && hasOpsPosition && !hasOppositeDirection)
      return(false);
   if(hasOpsPosition && hasOppositeDirection)
   {
      if(InpScalperOppositeSignalMode == TPP5_SCALPER_OPPOSITE_IGNORE) return(false);
      if(!CloseOpenOpsPositions(dir, signalKey)) return(false);
   }
   if(hasOpsPosition && hasSameDirection && !hasOppositeDirection)
      return(false);

   double pointValue = ScalperPointValue();
   if(pointValue <= 0.0) return(false);
   long digitsLong = _Digits;
   SymbolInfoInteger(_Symbol, SYMBOL_DIGITS, digitsLong);
   int digitsLocal = (int)digitsLong;
   long stopsLevelLong = 0;
   SymbolInfoInteger(_Symbol, SYMBOL_TRADE_STOPS_LEVEL, stopsLevelLong);
   int tpPoints = 0, slPoints = 0;
   bool atrTpApplied = false, atrSlApplied = false;
   ResolveScalperRiskPoints(1, (int)MathMax(0, stopsLevelLong), tpPoints, slPoints, atrTpApplied, atrSlApplied);
   double volume = 0.0, expectedTpMoney = 0.0, expectedSlMoney = 0.0;
   ResolveScalperAutoLots(tpPoints, slPoints, volume, expectedTpMoney, expectedSlMoney);
   if(volume <= 0.0) return(false);
   double price = EntryPriceForDirection(dir);
   if(price <= 0.0) return(false);
   double sl = 0.0, tp = 0.0;
   if(dir == "call")
   {
      sl = NormalizeDouble(price - (slPoints * pointValue), digitsLocal);
      tp = NormalizeDouble(price + (tpPoints * pointValue), digitsLocal);
   }
   else
   {
      sl = NormalizeDouble(price + (slPoints * pointValue), digitsLocal);
      tp = NormalizeDouble(price - (tpPoints * pointValue), digitsLocal);
   }
   g_trade.SetExpertMagicNumber(TPP5_SCALPER_MAGIC);
   g_trade.SetDeviationInPoints(20);
   g_trade.SetTypeFillingBySymbol(_Symbol);
   string comment = "TPP5 Scalper TP sig=" + signalDir;
   bool sent = (dir == "call" ? g_trade.Buy(volume, _Symbol, price, sl, tp, comment) : g_trade.Sell(volume, _Symbol, price, sl, tp, comment));
   if(!sent) return(false);
   if(OpsMgmtEnabled())
      SetOpsMgmtPendingEntry(expectedSlMoney, expectedTpMoney, volume, g_opsMgmtLevel, g_opsMgmtHand);
   if(InpEnableLog)
      Print("TPP5 ops aberto: dir=", dir, " lot=", DoubleToString(volume, 2), " key=", signalKey);
   return(true);
}

void ApplyResultToScores(string resultValue, datetime resultTs = 0)
{
   string resultNorm = ToLowerText(TrimText(resultValue));
   if(resultNorm != "win" && resultNorm != "loss" && resultNorm != "draw")
      return;
   g_scoreSignals++;
   if(resultNorm == "win") g_scoreWins++;
   else if(resultNorm == "loss") g_scoreLosses++;
   else g_scoreDraws++;

   double stakeUsed = CurrentBinaryStake();
   double profitStake = 0.0;
   if(resultNorm == "win")
      profitStake = RoundBinaryMoney(stakeUsed * BinaryPayoutRate());
   AdvanceBinaryMgmtFromResult(resultNorm, stakeUsed, profitStake);
   BacktestRegisterBinaryResult(resultNorm, resultTs);
}

string ResolveHistoricalResult(string direction,int signalShift)
{
   if(signalShift < 1) return("unknown");
   double entryPrice = iClose(_Symbol,_Period,signalShift);
   double closePrice = iClose(_Symbol,_Period,signalShift - 1);
   if(entryPrice <= 0.0 || closePrice <= 0.0) return("unknown");
   double diff = (NormalizeDirection(direction) == "call" ? (closePrice - entryPrice) : (entryPrice - closePrice));
   if(diff > 0.0) return("win");
   if(diff < 0.0) return("loss");
   return("draw");
}

void DrawTouchMarker(bool lowerTouch,datetime barTime,double price)
{
   if(!InpDrawTouchMarkers || barTime <= 0 || price <= 0.0) return;
   string name = "TPP5_TOUCH_" + IntegerToString((int)barTime) + (lowerTouch ? "_L" : "_U");
   if(ObjectFind(0,name) < 0)
      ObjectCreate(0,name,OBJ_ARROW,0,barTime,price);
   ObjectSetInteger(0,name,OBJPROP_ARROWCODE,159);
   ObjectSetInteger(0,name,OBJPROP_COLOR,(lowerTouch ? InpTouchLowerColor : InpTouchUpperColor));
   ObjectSetInteger(0,name,OBJPROP_WIDTH,1);
   ObjectSetInteger(0,name,OBJPROP_HIDDEN,false);
   ObjectSetInteger(0,name,OBJPROP_SELECTABLE,false);
}

void DrawSignal(string direction,datetime signalBarTime,double anchorPrice,string resultValue)
{
   if(!InpDrawSignals || signalBarTime <= 0 || anchorPrice <= 0.0) return;
   string dir = NormalizeDirection(direction);
   string suffix = (dir == "call" ? "_CALL" : "_PUT");
   string arrowName = "TPP5_SIG_" + IntegerToString((int)signalBarTime) + suffix;
   if(ObjectFind(0,arrowName) < 0)
      ObjectCreate(0,arrowName,OBJ_ARROW,0,signalBarTime,anchorPrice);
   ObjectSetInteger(0,arrowName,OBJPROP_ARROWCODE,(dir == "call" ? 233 : 234));
   ObjectSetInteger(0,arrowName,OBJPROP_COLOR,(dir == "call" ? InpCallColor : InpPutColor));
   ObjectSetInteger(0,arrowName,OBJPROP_WIDTH,1);
   ObjectSetInteger(0,arrowName,OBJPROP_HIDDEN,false);
   ObjectSetInteger(0,arrowName,OBJPROP_SELECTABLE,false);

   string labelName = "TPP5_LBL_" + IntegerToString((int)signalBarTime) + suffix;
   if(ObjectFind(0,labelName) < 0)
      ObjectCreate(0,labelName,OBJ_TEXT,0,signalBarTime,anchorPrice);
   double offset = 14 * g_point;
   ObjectMove(0,labelName,0,signalBarTime,(dir == "call" ? anchorPrice - offset : anchorPrice + offset));
   ObjectSetString(0,labelName,OBJPROP_TEXT,StringFormat("TPP5 %s %s",ToUpperText(dir),ToUpperText(resultValue)));
   ObjectSetInteger(0,labelName,OBJPROP_COLOR,(dir == "call" ? InpCallColor : InpPutColor));
   ObjectSetInteger(0,labelName,OBJPROP_FONTSIZE,8);
   ObjectSetInteger(0,labelName,OBJPROP_HIDDEN,false);
   ObjectSetInteger(0,labelName,OBJPROP_SELECTABLE,false);
}

void DeleteVisuals()
{
   int total = ObjectsTotal(0,0,-1);
   for(int i = total - 1; i >= 0; i--)
   {
      string name = ObjectName(0,i,0,-1);
      if(StringFind(name,"TPP5_") == 0)
         ObjectDelete(0,name);
   }
}

string BuildSignalKey(datetime signalTs,string direction,datetime touchBarTime)
{
   return(_Symbol + "|" + GetTimeframeString() + "|" + NormalizeDirection(direction) + "|" + IntegerToString((int)signalTs) + "|" + IntegerToString((int)touchBarTime));
}

bool PostSignalJson(string json,string requestLabel)
{
   char data[];
   char result[];
   string resultHeaders = "";
   int len = StringLen(json);
   ArrayResize(data,len);
   for(int i=0;i<len;i++) data[i] = (char)StringGetCharacter(json,i);

   string headers = "Content-Type: application/json\r\n";
   headers += "Accept: application/json\r\n";
   headers += "Authorization: Bearer " + InpBearerToken + "\r\n";
   if(StringLen(TrimText(InpRobotId)) > 0)
      headers += "X-Robot-Id: " + InpRobotId + "\r\n";
   headers += "X-Client: mt5-tpp5-institutional\r\n";

   ResetLastError();
   int status = WebRequest("POST",InpApiUrl,headers,3000,data,result,resultHeaders);
   if(status == -1)
   {
      if(InpEnableLog)
         Print(requestLabel," HTTP falhou. erro=",GetLastError());
      return(false);
   }
   if(InpEnableLog)
      Print(requestLabel," HTTP status=",status," body=",CharArrayToString(result));
   return(status >= 200 && status < 300);
}

bool SendSignalToPanel(string direction,datetime signalTs,string signalKey,double levelPrice,datetime touchBarTime)
{
   if(!InpSendPanelSignal)
      return(true);
   if(MQLInfoInteger(MQL_TESTER) != 0)
      return(true);

   string json = "{";
   if(StringLen(TrimText(InpRobotId)) > 0)
      json += "\"robot_id\":\"" + InpRobotId + "\",";
   json += "\"symbol\":\"" + _Symbol + "\"";
   json += ",\"direction\":\"" + NormalizeDirection(direction) + "\"";
   json += ",\"timeframe\":\"" + GetTimeframeString() + "\"";
   json += ",\"timestamp\":" + IntegerToString((int)signalTs);
   json += ",\"action\":\"execute\"";
   json += ",\"fonte\":\"" + InpSignalFonte + "\"";
   json += ",\"source\":\"metatrader\"";
   json += ",\"event\":\"signal\"";
   json += ",\"signal_key\":\"" + signalKey + "\"";
   if(BinaryMgmtEnabled())
   {
      json += ",\"stake_multiplier\":" + DoubleToString(CurrentBinaryStake() / MathMax(0.01, InpBinaryBaseStake), 2);
      json += ",\"sg_payout_percent\":" + DoubleToString(InpBinaryPayoutPercent, 2);
      json += ",\"sg_mode\":\"" + SgModeText(InpBinarySgMode) + "\"";
   }
   if(levelPrice > 0.0)
      json += ",\"level_price\":" + DoubleToString(levelPrice,_Digits);
   if(touchBarTime > 0)
      json += ",\"touch_bar_ts\":" + IntegerToString((int)touchBarTime);
   json += ",\"pattern\":\"tpp5\"";
   json += ",\"level_disarmed\":true";
   json += "}";
   return(PostSignalJson(json,"Sinal TPP5"));
}

bool SendResultToPanel(string direction,datetime signalTs,string signalKey,string resultValue,double closePrice,datetime resolvedTs)
{
   if(!InpSendPanelSignal)
      return(true);
   if(MQLInfoInteger(MQL_TESTER) != 0)
      return(true);

   string json = "{";
   if(StringLen(TrimText(InpRobotId)) > 0)
      json += "\"robot_id\":\"" + InpRobotId + "\",";
   json += "\"symbol\":\"" + _Symbol + "\"";
   json += ",\"direction\":\"" + NormalizeDirection(direction) + "\"";
   json += ",\"timeframe\":\"" + GetTimeframeString() + "\"";
   json += ",\"timestamp\":" + IntegerToString((int)signalTs);
   json += ",\"event\":\"signal_result\"";
   json += ",\"signal_key\":\"" + signalKey + "\"";
   json += ",\"result\":\"" + ToLowerText(resultValue) + "\"";
   json += ",\"close_price\":" + DoubleToString(closePrice,_Digits);
   json += ",\"resolved_ts\":" + IntegerToString((int)resolvedTs);
   json += ",\"fonte\":\"" + InpSignalFonte + "\"";
   json += ",\"source\":\"metatrader\"";
   json += "}";
   return(PostSignalJson(json,"Resultado TPP5"));
}

void BackfillHistory()
{
   DeleteVisuals();
   ResetScores();
   ResetDiagCounters();
   int maxShift = MathMin(Bars(_Symbol,_Period) - 2, MathMax(50,InpBackfillBars));
   for(int shift = maxShift; shift >= 1; shift--)
   {
      string direction = "";
      datetime touchBarTime = 0;
      double touchBandPrice = 0.0;
      string blockReason = "";
      if(!EvaluateSignalCandidate(shift,direction,touchBarTime,touchBandPrice,blockReason))
         continue;

      double touchPrice = (NormalizeDirection(direction) == "call" ? iLow(_Symbol,_Period,iBarShift(_Symbol,_Period,touchBarTime,true)) : iHigh(_Symbol,_Period,iBarShift(_Symbol,_Period,touchBarTime,true)));
      DrawTouchMarker(NormalizeDirection(direction) == "call",touchBarTime,touchPrice);
      string resultValue = ResolveHistoricalResult(direction,shift);
      double anchorPrice = (NormalizeDirection(direction) == "call" ? iLow(_Symbol,_Period,shift) : iHigh(_Symbol,_Period,shift));
      DrawSignal(direction,iTime(_Symbol,_Period,shift),anchorPrice,resultValue);
      datetime resultTs = HistoricalSignalTimestamp(shift - 1);
      ApplyResultToScores(resultValue, resultTs);

      if(InpEnableScalperMode)
      {
         string opsResult = "";
         double stakeMoney = 0.0, profitMoney = 0.0, closedLots = 0.0;
         if(ResolveHistoricalScalperResult(direction, shift, opsResult, stakeMoney, profitMoney, closedLots))
         {
            g_opsMgmtLevel = MathMax(1, g_opsMgmtLevel);
            g_opsMgmtHand = MathMax(1, g_opsMgmtHand);
            ApplyResultToOpsScores(opsResult, resultTs);
            if(OpsMgmtEnabled())
            {
               RegisterOpsMgmtLevelCount(MathMax(0, g_opsMgmtLevel - 1));
               UpdateOpsMgmtExtremes(MathMax(0, g_opsMgmtLevel - 1), closedLots);
               AdvanceOpsMgmtFromClosedTrade(opsResult, stakeMoney, profitMoney, closedLots);
            }
         }
      }
   }
   PrintDiagCounters("backfill");
   if(MQLInfoInteger(MQL_TESTER) != 0)
      WriteBacktestReportTxt();
}

void TriggerLiveSignal(string direction,datetime touchBarTime,double touchBandPrice)
{
   datetime signalBarTime = iTime(_Symbol,_Period,1);
   datetime signalTs = HistoricalSignalTimestamp(1);
   string signalKey = BuildSignalKey(signalTs,direction,touchBarTime);
   double anchorPrice = (NormalizeDirection(direction) == "call" ? iLow(_Symbol,_Period,1) : iHigh(_Symbol,_Period,1));
   DrawSignal(direction,signalBarTime,anchorPrice,"pend");
   int touchShift = iBarShift(_Symbol,_Period,touchBarTime,true);
   if(touchShift >= 0)
   {
      double touchPrice = (NormalizeDirection(direction) == "call" ? iLow(_Symbol,_Period,touchShift) : iHigh(_Symbol,_Period,touchShift));
      DrawTouchMarker(NormalizeDirection(direction) == "call",touchBarTime,touchPrice);
   }

   SendSignalToPanel(direction,signalTs,signalKey,touchBandPrice,touchBarTime);
   if(InpEnableScalperMode)
      TryOpenScalperTrade(direction, signalKey);
   g_pendingActive = true;
   g_pendingIsCall = (NormalizeDirection(direction) == "call");
   g_pendingEntryPrice = iClose(_Symbol,_Period,1);
   g_pendingSignalBarTime = signalBarTime;
   g_pendingSignalTs = signalTs;
   g_pendingSignalKey = signalKey;
   g_lastLiveSignalBarTime = signalBarTime;
   g_lastStatus = "Sinal " + ToUpperText(direction) + " enviado";
   g_lastBlockReason = "-";
   if(InpEnableLog)
      Print("TPP5: sinal ",ToUpperText(direction)," enviado em ",TimeToString(signalBarTime,TIME_DATE|TIME_MINUTES)," key=",signalKey);
   RefreshChartUi();
}

void ResolvePendingSignal()
{
   if(!g_pendingActive) return;
   double closePrice = iClose(_Symbol,_Period,1);
   if(closePrice <= 0.0 || g_pendingEntryPrice <= 0.0) return;

   string direction = (g_pendingIsCall ? "call" : "put");
   string resultValue = "draw";
   double diff = (g_pendingIsCall ? (closePrice - g_pendingEntryPrice) : (g_pendingEntryPrice - closePrice));
   if(diff > 0.0) resultValue = "win";
   else if(diff < 0.0) resultValue = "loss";

   ApplyResultToScores(resultValue, TimeCurrent());
   SendResultToPanel(direction,g_pendingSignalTs,g_pendingSignalKey,resultValue,closePrice,TimeCurrent());
   g_lastStatus = "Ultimo resultado: " + ToUpperText(resultValue);
   g_pendingActive = false;
   g_pendingEntryPrice = 0.0;
   g_pendingSignalBarTime = 0;
   g_pendingSignalTs = 0;
   g_pendingSignalKey = "";
   if(InpEnableLog)
      Print("TPP5: resultado ",ToUpperText(resultValue)," fechado em ",_Symbol," dir=",direction);
   RefreshChartUi();
}

void UpdateChartComment()
{
   if(!ShouldRefreshUi())
      return;
   RefreshChartUi();
}

void OnTradeTransaction(const MqlTradeTransaction &trans,
                        const MqlTradeRequest &request,
                        const MqlTradeResult &result)
{
   if(trans.type != TRADE_TRANSACTION_DEAL_ADD || trans.deal <= 0)
      return;
   if(!HistoryDealSelect(trans.deal))
      return;
   if(HistoryDealGetString(trans.deal, DEAL_SYMBOL) != _Symbol)
      return;
   if((long)HistoryDealGetInteger(trans.deal, DEAL_MAGIC) != TPP5_SCALPER_MAGIC)
      return;

   ENUM_DEAL_ENTRY entry = (ENUM_DEAL_ENTRY)HistoryDealGetInteger(trans.deal, DEAL_ENTRY);
   string comment = HistoryDealGetString(trans.deal, DEAL_COMMENT);
   ulong positionId = (ulong)HistoryDealGetInteger(trans.deal, DEAL_POSITION_ID);

   if(entry == DEAL_ENTRY_IN)
   {
      if(StringFind(comment, "TPP5 Scalper TP") >= 0)
      {
         TrackOpsTpPosition(positionId);
         RegisterOpsMgmtTrackedPosition(positionId);
      }
      return;
   }

   if(entry != DEAL_ENTRY_OUT && entry != DEAL_ENTRY_OUT_BY)
      return;

   bool isOpsPosition = (StringFind(comment, "TPP5 Scalper TP") >= 0);
   if(!isOpsPosition)
      isOpsPosition = ConsumeTrackedOpsTpPosition(positionId);
   else
      ConsumeTrackedOpsTpPosition(positionId);
   if(!isOpsPosition)
      return;

   double mgmtStakeMoney = 0.0, mgmtProfitMoney = 0.0, mgmtLots = 0.0;
   int mgmtLevel = 1, mgmtHand = 1;
   bool hasMgmtTracked = ConsumeOpsMgmtTrackedPosition(positionId, mgmtStakeMoney, mgmtProfitMoney, mgmtLots, mgmtLevel, mgmtHand);

   ENUM_DEAL_REASON reason = (ENUM_DEAL_REASON)HistoryDealGetInteger(trans.deal, DEAL_REASON);
   double profit = HistoryDealGetDouble(trans.deal, DEAL_PROFIT) +
                   HistoryDealGetDouble(trans.deal, DEAL_SWAP) +
                   HistoryDealGetDouble(trans.deal, DEAL_COMMISSION);
   string resultValue = "draw";
   if(reason == DEAL_REASON_TP) resultValue = "win";
   else if(reason == DEAL_REASON_SL) resultValue = "loss";
   else if(profit > 0.0) resultValue = "win";
   else if(profit < 0.0) resultValue = "loss";

   datetime dealTs = (datetime)HistoryDealGetInteger(trans.deal, DEAL_TIME);
   ApplyResultToOpsScores(resultValue, dealTs);
   if(OpsMgmtEnabled())
   {
      g_opsMgmtLevel = mgmtLevel;
      g_opsMgmtHand = mgmtHand;
      if(hasMgmtTracked)
      {
         RegisterOpsMgmtLevelCount(MathMax(0, mgmtLevel - 1));
         AdvanceOpsMgmtFromClosedTrade(resultValue, mgmtStakeMoney, mgmtProfitMoney, mgmtLots);
      }
      else
         ResetOpsMgmtCycle();
   }
   RefreshChartUi();
}

void ProcessNewClosedBar()
{
   ResolvePendingSignal();

   string direction = "";
   datetime touchBarTime = 0;
   double touchBandPrice = 0.0;
   string blockReason = "";
   if(EvaluateSignalCandidate(1,direction,touchBarTime,touchBandPrice,blockReason))
   {
      datetime signalBarTime = iTime(_Symbol,_Period,1);
      if(signalBarTime != g_lastLiveSignalBarTime)
         TriggerLiveSignal(direction,touchBarTime,touchBandPrice);
   }
   else if(blockReason != "")
   {
      g_lastStatus = "Sem sinal";
      g_lastBlockReason = blockReason;
      if(InpEnableLog && MQLInfoInteger(MQL_TESTER) == 0)
         Print("TPP5: sinal bloqueado em ",_Symbol," motivo=",blockReason);
   }
   RefreshChartUi();
}

int OnInit()
{
   g_point = SymbolInfoDouble(_Symbol,SYMBOL_POINT);
   if(g_point <= 0.0) g_point = _Point;
   ResetDiagCounters();
   if(!EnsureHandles())
   {
      Print("TPP5: falha ao criar handles dos indicadores.");
      return(INIT_FAILED);
   }
   // Aguarda indicadores calcularem no tester/chart.
   for(int w = 0; w < 50; w++)
   {
      if(BarsCalculated(g_fastEmaHandle) > 210
         && BarsCalculated(g_slowEmaHandle) > 210
         && BarsCalculated(g_rsiHandle) > 30
         && BarsCalculated(g_bandsHandle) > 30
         && BarsCalculated(g_atrHandle) > 30)
         break;
      Sleep(50);
   }
   Print("TPP5 init: symbol=", _Symbol,
         " digits=", IntegerToString((int)SymbolInfoInteger(_Symbol, SYMBOL_DIGITS)),
         " point=", DoubleToString(g_point, _Digits),
         " TF=", GetTimeframeString(),
         " levelFilter=", (InpEnableLevelFilter ? "ON" : "OFF"),
         " slopeMin=", DoubleToString(InpMinEmaSlopePrice, 2),
         " rsiCALL=", DoubleToString(InpCallRsiMin, 0), "-", DoubleToString(InpCallRsiMax, 0),
         " rsiPUT=", DoubleToString(InpPutRsiMin, 0), "-", DoubleToString(InpPutRsiMax, 0));
   _AttachChartIndicatorsIfNeeded();
   if(InpBackfillOnInit)
      BackfillHistory();
   g_lastClosedBarTime = iTime(_Symbol,_Period,1);
   RefreshChartUi();
   return(INIT_SUCCEEDED);
}

void OnDeinit(const int reason)
{
   PrintDiagCounters("deinit");
   DeleteTpp5Ui();
   Comment("");
   if(g_fastEmaHandle != INVALID_HANDLE) IndicatorRelease(g_fastEmaHandle);
   if(g_slowEmaHandle != INVALID_HANDLE) IndicatorRelease(g_slowEmaHandle);
   if(g_rsiHandle != INVALID_HANDLE) IndicatorRelease(g_rsiHandle);
   if(g_bandsHandle != INVALID_HANDLE) IndicatorRelease(g_bandsHandle);
   if(g_atrHandle != INVALID_HANDLE) IndicatorRelease(g_atrHandle);
}

void OnTick()
{
   if(!EnsureHandles())
      return;
   _AttachChartIndicatorsIfNeeded();

   datetime currentClosedBarTime = iTime(_Symbol,_Period,1);
   if(currentClosedBarTime > 0 && currentClosedBarTime != g_lastClosedBarTime)
   {
      g_lastClosedBarTime = currentClosedBarTime;
      ProcessNewClosedBar();
   }
   UpdateChartComment();
}
