#property copyright "Copyright 2026, GC Softwares"
#property link      "https://gcsoftwares.com"
#property version   "1.00"
#property description "EA SMA 99/200 Retracao M30 - Opcoes Binarias (toque + rejeicao na media)"

#include <Trade/Trade.mqh>

enum ENUM_SMA99200_SCALPER_OPPOSITE_MODE
{
   SMA99200_SCALPER_OPPOSITE_REVERSE = 0,
   SMA99200_SCALPER_OPPOSITE_IGNORE = 1
};

#define SMA99200_SCALPER_MAGIC 260712
#define SMA99200_UI_REFRESH_MS 1000

enum ENUM_SMA99200_SG_MODE
{
   SMA99200_SG_WITH_LEVELS = 0,     // Gale com niveis + mao1/mao2
   SMA99200_SG_SOROS_ONLY = 1,      // Somente Soros mao1/mao2 sem niveis
   SMA99200_SG_FULL_RECOVERY = 2    // Recuperar prejuizo acumulado em 1 operacao (sem mao1/mao2)
};

input group "Conexao e Painel"
input string InpApiUrl = "https://gcsoftwares.com/api/signals"; // URL da API
input string InpBearerToken = "wcClv0vHJmGSXTuDBJOAJXMj7EKg0lDP9kVwKzu9KUAGp4o3IyjBGhXjWgGG66oC"; // Token Bearer
input string InpRobotId = "demo"; // ID do robo
input string InpSignalFonte = "sma99_200_m30"; // Fonte do sinal
input bool   InpSendPanelSignal = true; // Enviar sinal ao painel
input bool   InpEnableLog = true; // Logs detalhados

input group "Setup SMA 99/200 - Retracao M30"
input int    InpSmaFastPeriod = 99;   // SMA proxima (99)
input int    InpSmaSlowPeriod = 200;  // SMA lenta (200)
input int    InpExpiryMinutes = 0;    // 0 = 1 vela do grafico
input int    InpSmaTouchTolerancePoints = 5; // tolerancia de toque na SMA
input double InpMinCandleRangeAtrMult = 1.0; // candle esticado: range >= ATR * mult (0=desliga filtro ATR)
input int    InpAtrPeriod = 14;
input double InpMinBodyToRangeRatio = 0.55; // corpo minimo / range (0=desliga)
input bool   InpRequireApproachTowardSma = true; // exige aproximacao (open longe, close perto ou toque)
input bool   InpUseEitherSma = true; // true=99 OU 200; false=exige toque em ambas (nao usar)
input bool   InpPreferCloserSma = true; // se tocar as duas, usa a mais proxima do close
input bool   InpWarnIfNotM30 = true;

input group "Visual e Backfill"
input bool   InpAttachIndicatorsToChart = true; // Mostrar as duas SMAs no grafico
input bool   InpDrawSignals = true; // Desenhar setas CALL/PUT
input bool   InpBackfillOnInit = true; // Reconstruir historico ao iniciar
input int    InpBackfillBars = 800; // Quantidade de candles do backfill
input color  InpCallColor = clrLime; // Cor do CALL
input color  InpPutColor = clrTomato; // Cor do PUT

input group "Painel e Relatorio"
input bool   InpEnableScorePanel = true; // Mostrar placar e gestao na UI
input int    InpUiCorner = CORNER_LEFT_UPPER; // Canto do painel esquerdo
input int    InpUiAnchorX = 12; // Posicao X do painel esquerdo
input int    InpUiAnchorY = 12; // Posicao Y do painel esquerdo
input bool   InpSaveBacktestReportTxt = true; // Salvar relatorio TXT no backtest

input group "Gestao Soros/Gale - Opcoes Binarias"
input bool   InpEnableBinarySorosGale = true; // Ativar gestao Soros/Gale em niveis (igual ao robo)
input ENUM_SMA99200_SG_MODE InpBinarySgMode = SMA99200_SG_WITH_LEVELS; // Com niveis + mao1/mao2 (padrao do robo)
input int    InpBinarySorosGaleLevels = 20; // Niveis maximos de gale
input double InpBinaryBaseStake = 10.0; // Entrada inicial simulada (R$) - mao 1 do nivel 1
input double InpBinaryPayoutPercent = 85.0; // Payout % para calcular mao 2 e lucro (ex.: 85)
input bool   InpBinarySingleHandRecovery = false; // false = 2 maos por nivel (igual ao robo)

input group "Opcional - TP/SL no MT5 (nao e o operacional binario)"
input bool   InpEnableScalperMode = false; // OFF por padrao: operacional e de opcoes binarias
input int    InpScalperTakeProfitPoints = 800; // Take profit em pontos
input int    InpScalperStopLossPoints = 500; // Stop loss em pontos
input bool   InpScalperAutoLotByMoney = false; // true=ignora lote fixo e calcula pelo risco USD; false=usa lote fixo
input double InpScalperLots = 0.01; // Lote fixo (so vale se "Calcular lote pelo risco" = false, na entrada base)
input double InpScalperStopLossUsd = 4.0; // Risco alvo em USD (so vale se calcular lote pelo risco = true)
input bool   InpScalperUseAtrTakeProfit = false; // TP por ATR
input bool   InpScalperUseAtrStopLoss = false; // SL por ATR
input int    InpScalperAtrPeriod = 14; // Periodo do ATR
input double InpScalperAtrTakeProfitMultiplier = 2.5; // Multiplicador ATR no TP
input double InpScalperAtrStopLossMultiplier = 1.5; // Multiplicador ATR no SL
input ENUM_SMA99200_SCALPER_OPPOSITE_MODE InpScalperOppositeSignalMode = SMA99200_SCALPER_OPPOSITE_REVERSE; // Sinal com ordem aberta
input bool   InpScalperInvertDirection = false; // Inverter direcao do TP/SL

input group "Opcional - Gestao Soros/Gale TP/SL"
input bool   InpEnableScalperSorosGale = false; // Ativar gestao Soros/Gale no lote
input ENUM_SMA99200_SG_MODE InpOpsSgMode = SMA99200_SG_WITH_LEVELS; // Modo da gestao operacional
// FULL_RECOVERY: sem mao1/mao2; loss soma prejuizo; proxima operacao tenta recuperar tudo no TP.
input int    InpScalperSorosGaleLevels = 3; // Niveis maximos de gale
input bool   InpScalperSingleHandRecovery = false; // Recuperar cada nivel em uma mao

CTrade   g_trade;
int      g_smaFastHandle = INVALID_HANDLE;
int      g_smaSlowHandle = INVALID_HANDLE;
int      g_atrHandle = INVALID_HANDLE;
int      g_scalperAtrHandle = INVALID_HANDLE;
bool     g_scalperAtrShared = false;
double   g_point = 0.0;
datetime g_lastClosedBarTime = 0;
datetime g_lastLiveSignalBarTime = 0;
ulong    g_lastUiRefreshMs = 0;

bool     g_pendingActive = false;
bool     g_pendingIsCall = false;
double   g_pendingEntryPrice = 0.0;
datetime g_pendingSignalBarTime = 0;
datetime g_pendingSignalTs = 0;
datetime g_pendingExpiryTs = 0;
string   g_pendingSignalKey = "";
bool     g_indicatorsAttached = false;

int      g_scoreSignals = 0;
int      g_scoreWins = 0;
int      g_scoreLosses = 0;
int      g_scoreDraws = 0;
double   g_binSessionProfit = 0.0; // Lucro/prejuizo simulado (R$)
double   g_binSessionStaked = 0.0; // Total apostado simulado (R$)
string   g_lastStatus = "Aguardando";
string   g_lastBlockReason = "-";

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

string TimeframeToText(ENUM_TIMEFRAMES tf)
{
   if(tf == PERIOD_M1) return("M1");
   if(tf == PERIOD_M5) return("M5");
   if(tf == PERIOD_M15) return("M15");
   if(tf == PERIOD_M30) return("M30");
   if(tf == PERIOD_H1) return("H1");
   if(tf == PERIOD_H4) return("H4");
   if(tf == PERIOD_D1) return("D1");
   if(tf == PERIOD_W1) return("W1");
   if(tf == PERIOD_MN1) return("MN1");
   return(IntegerToString((int)tf));
}

string GetTimeframeString()
{
   return(TimeframeToText(_Period));
}

double TouchTolerancePrice()
{
   double point = (g_point > 0.0 ? g_point : _Point);
   return(MathMax(0, InpSmaTouchTolerancePoints) * point);
}

int EffectiveExpirySeconds()
{
   if(InpExpiryMinutes > 0)
      return(MathMax(60,InpExpiryMinutes * 60));
   int tfSeconds = PeriodSeconds(_Period);
   return(tfSeconds > 0 ? tfSeconds : 60);
}

datetime HistoricalSignalTimestamp(int signalShift)
{
   datetime signalBar = iTime(_Symbol,_Period,signalShift);
   if(signalBar <= 0) return(0);
   int tfSeconds = PeriodSeconds(_Period);
   if(tfSeconds <= 0) tfSeconds = 60;
   return(signalBar + tfSeconds);
}

bool NeedMainAtrHandle()
{
   return(InpMinCandleRangeAtrMult > 0.0);
}

bool NeedScalperAtrHandle()
{
   return(InpScalperUseAtrTakeProfit || InpScalperUseAtrStopLoss);
}

bool EnsureHandles()
{
   if(g_smaFastHandle == INVALID_HANDLE)
      g_smaFastHandle = iMA(_Symbol,_Period,MathMax(2,InpSmaFastPeriod),0,MODE_SMA,PRICE_CLOSE);
   if(g_smaSlowHandle == INVALID_HANDLE)
      g_smaSlowHandle = iMA(_Symbol,_Period,MathMax(2,InpSmaSlowPeriod),0,MODE_SMA,PRICE_CLOSE);

   int atrPeriod = MathMax(1, InpAtrPeriod);
   int scalperAtrPeriod = MathMax(1, InpScalperAtrPeriod);
   bool needMainAtr = NeedMainAtrHandle();
   bool needScalperAtr = NeedScalperAtrHandle();

   if(needMainAtr && g_atrHandle == INVALID_HANDLE)
      g_atrHandle = iATR(_Symbol,_Period,atrPeriod);

   if(needScalperAtr)
   {
      if(needMainAtr && scalperAtrPeriod == atrPeriod && g_atrHandle != INVALID_HANDLE)
      {
         g_scalperAtrHandle = g_atrHandle;
         g_scalperAtrShared = true;
      }
      else if(g_scalperAtrHandle == INVALID_HANDLE || (g_scalperAtrShared && scalperAtrPeriod != atrPeriod))
      {
         if(g_scalperAtrShared)
         {
            g_scalperAtrHandle = INVALID_HANDLE;
            g_scalperAtrShared = false;
         }
         if(g_scalperAtrHandle == INVALID_HANDLE)
            g_scalperAtrHandle = iATR(_Symbol,_Period,scalperAtrPeriod);
      }
   }

   if(g_smaFastHandle == INVALID_HANDLE || g_smaSlowHandle == INVALID_HANDLE)
      return(false);
   if(needMainAtr && g_atrHandle == INVALID_HANDLE)
      return(false);
   if(needScalperAtr && g_scalperAtrHandle == INVALID_HANDLE)
      return(false);
   return(true);
}

void _AttachChartIndicatorsIfNeeded()
{
   if(!InpAttachIndicatorsToChart) return;
   if(g_indicatorsAttached) return;
   if(!EnsureHandles()) return;

   bool ok = true;
   if(!ChartIndicatorAdd(0,0,g_smaFastHandle)) ok = false;
   if(!ChartIndicatorAdd(0,0,g_smaSlowHandle)) ok = false;

   g_indicatorsAttached = true;
   if(InpEnableLog)
      Print("SMA99200: indicadores anexados ao grafico. ok=", (ok ? "true" : "false"));
   ChartRedraw(0);
}

bool ReadSmaPair(int shift,double &smaFast,double &smaSlow)
{
   smaFast = 0.0;
   smaSlow = 0.0;
   if(shift < 0) return(false);
   if(!ReadBufferValue(g_smaFastHandle,0,shift,smaFast)) return(false);
   if(!ReadBufferValue(g_smaSlowHandle,0,shift,smaSlow)) return(false);
   return(smaFast > 0.0 && smaSlow > 0.0);
}

bool TouchesSma(double high,double low,double sma,double tol)
{
   if(sma <= 0.0) return(false);
   return(low <= (sma + tol) && high >= (sma - tol));
}

bool IsExtendedCandle(int shift,string &blockReason)
{
   double high = iHigh(_Symbol,_Period,shift);
   double low = iLow(_Symbol,_Period,shift);
   double open = iOpen(_Symbol,_Period,shift);
   double close = iClose(_Symbol,_Period,shift);
   double range = high - low;
   if(range <= 0.0)
   {
      blockReason = "Candle sem range";
      return(false);
   }

   if(InpMinBodyToRangeRatio > 0.0)
   {
      double body = MathAbs(close - open);
      double ratio = body / range;
      if(ratio < InpMinBodyToRangeRatio)
      {
         blockReason = "Corpo curto (" + DoubleToString(ratio,2) + " < " + DoubleToString(InpMinBodyToRangeRatio,2) + ")";
         return(false);
      }
   }

   if(InpMinCandleRangeAtrMult > 0.0)
   {
      double atr = 0.0;
      if(!ReadBufferValue(g_atrHandle,0,shift,atr) || atr <= 0.0)
      {
         blockReason = "ATR indisponivel";
         return(false);
      }
      double minRange = atr * InpMinCandleRangeAtrMult;
      if(range < minRange)
      {
         blockReason = "Candle nao esticado (range < ATR*" + DoubleToString(InpMinCandleRangeAtrMult,2) + ")";
         return(false);
      }
   }
   return(true);
}

// Retorna: 1=CALL (abordagem de cima), -1=PUT (abordagem de baixo), 0=ambiguo/sem sinal
int DirectionFromSmaTouch(double open,double high,double low,double close,double sma,double tol,string &blockReason)
{
   blockReason = "";
   if(!TouchesSma(high,low,sma,tol))
      return(0);

   bool openAbove = (open > sma + tol);
   bool openBelow = (open < sma - tol);
   if(!openAbove && !openBelow)
   {
      // Open ambiguo na zona da SMA: usa close vs open como desempate fraco
      if(close < open && high >= sma - tol)
         openAbove = true;
      else if(close > open && low <= sma + tol)
         openBelow = true;
      else
      {
         blockReason = "Open ambiguo na SMA";
         return(0);
      }
   }

   double openDist = MathAbs(open - sma);
   double closeDist = MathAbs(close - sma);

   if(openAbove)
   {
      // Vinha de cima -> CALL (retracao para cima)
      if(InpRequireApproachTowardSma)
      {
         bool approached = (openDist > closeDist);
         bool rejectionBear = (high >= sma - tol && close <= open);
         if(!approached && !rejectionBear)
         {
            blockReason = "Sem aproximacao CALL na SMA";
            return(0);
         }
      }
      return(1);
   }

   if(openBelow)
   {
      // Vinha de baixo -> PUT (retracao para baixo)
      if(InpRequireApproachTowardSma)
      {
         bool approached = (openDist > closeDist);
         bool rejectionBull = (low <= sma + tol && close >= open);
         if(!approached && !rejectionBull)
         {
            blockReason = "Sem aproximacao PUT na SMA";
            return(0);
         }
      }
      return(-1);
   }
   return(0);
}

bool ProbeFormingRetracement(bool &formingCall,bool &formingPut)
{
   formingCall = false;
   formingPut = false;
   if(!EnsureHandles()) return(false);

   double smaFast = 0.0, smaSlow = 0.0;
   if(!ReadSmaPair(0,smaFast,smaSlow)) return(false);

   double high = iHigh(_Symbol,_Period,0);
   double low = iLow(_Symbol,_Period,0);
   double open = iOpen(_Symbol,_Period,0);
   double close = iClose(_Symbol,_Period,0);
   double tol = TouchTolerancePrice();
   string dummy = "";

   double range = high - low;
   if(range <= 0.0) return(true);

   bool touchFast = TouchesSma(high,low,smaFast,tol);
   bool touchSlow = TouchesSma(high,low,smaSlow,tol);
   if(!touchFast && !touchSlow) return(true);

   int dirFast = (touchFast ? DirectionFromSmaTouch(open,high,low,close,smaFast,tol,dummy) : 0);
   int dirSlow = (touchSlow ? DirectionFromSmaTouch(open,high,low,close,smaSlow,tol,dummy) : 0);

   int dir = 0;
   if(touchFast && touchSlow)
   {
      if(dirFast != 0 && dirSlow != 0 && dirFast != dirSlow)
         return(true);
      dir = (dirFast != 0 ? dirFast : dirSlow);
   }
   else if(touchFast)
      dir = dirFast;
   else
      dir = dirSlow;

   if(dir > 0) formingCall = true;
   else if(dir < 0) formingPut = true;
   return(true);
}

void UpdateFormingCrossStatus()
{
   if(g_pendingActive) return;
   if(!EnsureHandles()) return;

   bool formingCall = false, formingPut = false;
   if(!ProbeFormingRetracement(formingCall,formingPut)) return;
   string tf = GetTimeframeString();
   if(formingCall)
   {
      g_lastStatus = "Candle esticado em formacao em direcao a SMA (CALL)";
      g_lastBlockReason = "Opcao binaria: aguardando fechamento " + tf + " para CALL";
   }
   else if(formingPut)
   {
      g_lastStatus = "Candle esticado em formacao em direcao a SMA (PUT)";
      g_lastBlockReason = "Opcao binaria: aguardando fechamento " + tf + " para PUT";
   }
   else if(StringFind(g_lastBlockReason,"Aguardando fechamento") == 0
           || StringFind(g_lastStatus,"em formacao") >= 0)
   {
      g_lastStatus = "Aguardando retracao SMA";
      g_lastBlockReason = "Aguardando candle esticado tocando SMA "
                          + IntegerToString(InpSmaFastPeriod) + "/"
                          + IntegerToString(InpSmaSlowPeriod);
   }
}

bool EvaluateSignalCandidate(int signalShift,string &direction,datetime &touchBarTime,double &touchBandPrice,string &blockReason)
{
   direction = "";
   touchBarTime = 0;
   touchBandPrice = 0.0;
   blockReason = "";

   // So avalia vela JA FECHADA (shift >= 1). Nunca entra no candle em formacao.
   if(signalShift < 1)
   {
      blockReason = "Aguardando fechamento da vela " + GetTimeframeString();
      return(false);
   }
   if(Bars(_Symbol,_Period) < (MathMax(InpSmaFastPeriod,InpSmaSlowPeriod) + signalShift + 5))
      return(false);
   if(!EnsureHandles()) return(false);

   if(!IsExtendedCandle(signalShift,blockReason))
      return(false);

   double smaFast = 0.0, smaSlow = 0.0;
   if(!ReadSmaPair(signalShift,smaFast,smaSlow))
   {
      blockReason = "SMA indisponivel";
      return(false);
   }

   double high = iHigh(_Symbol,_Period,signalShift);
   double low = iLow(_Symbol,_Period,signalShift);
   double open = iOpen(_Symbol,_Period,signalShift);
   double close = iClose(_Symbol,_Period,signalShift);
   double tol = TouchTolerancePrice();

   bool touchFast = TouchesSma(high,low,smaFast,tol);
   bool touchSlow = TouchesSma(high,low,smaSlow,tol);

   if(!InpUseEitherSma)
   {
      // Modo exigente (raro): precisa tocar as duas no mesmo candle
      if(!(touchFast && touchSlow))
      {
         blockReason = "Sem toque simultaneo nas duas SMAs";
         return(false);
      }
   }
   else if(!touchFast && !touchSlow)
   {
      blockReason = "Sem toque na SMA " + IntegerToString(InpSmaFastPeriod) + "/" + IntegerToString(InpSmaSlowPeriod);
      return(false);
   }

   string reasonFast = "";
   string reasonSlow = "";
   int dirFast = (touchFast ? DirectionFromSmaTouch(open,high,low,close,smaFast,tol,reasonFast) : 0);
   int dirSlow = (touchSlow ? DirectionFromSmaTouch(open,high,low,close,smaSlow,tol,reasonSlow) : 0);

   int chosenDir = 0;
   double chosenSma = 0.0;

   if(touchFast && touchSlow)
   {
      if(dirFast != 0 && dirSlow != 0 && dirFast != dirSlow)
      {
         blockReason = "Toque nas duas SMAs com direcoes conflitantes";
         return(false);
      }

      if(dirFast != 0 && dirSlow != 0)
      {
         // Mesmo lado: escolhe SMA (mais proxima do close se configurado)
         if(InpPreferCloserSma)
         {
            double dFast = MathAbs(close - smaFast);
            double dSlow = MathAbs(close - smaSlow);
            if(dSlow < dFast)
            {
               chosenDir = dirSlow;
               chosenSma = smaSlow;
            }
            else
            {
               chosenDir = dirFast;
               chosenSma = smaFast;
            }
         }
         else
         {
            chosenDir = dirFast;
            chosenSma = smaFast;
         }
      }
      else if(dirFast != 0)
      {
         chosenDir = dirFast;
         chosenSma = smaFast;
      }
      else if(dirSlow != 0)
      {
         chosenDir = dirSlow;
         chosenSma = smaSlow;
      }
      else
      {
         blockReason = (reasonFast != "" ? reasonFast : reasonSlow);
         if(blockReason == "") blockReason = "Toque ambiguo nas SMAs";
         return(false);
      }
   }
   else if(touchFast)
   {
      if(dirFast == 0)
      {
         blockReason = (reasonFast != "" ? reasonFast : "Toque SMA" + IntegerToString(InpSmaFastPeriod) + " ambiguo");
         return(false);
      }
      chosenDir = dirFast;
      chosenSma = smaFast;
   }
   else
   {
      if(dirSlow == 0)
      {
         blockReason = (reasonSlow != "" ? reasonSlow : "Toque SMA" + IntegerToString(InpSmaSlowPeriod) + " ambiguo");
         return(false);
      }
      chosenDir = dirSlow;
      chosenSma = smaSlow;
   }

   if(chosenDir > 0)
      direction = "call";
   else if(chosenDir < 0)
      direction = "put";
   else
   {
      blockReason = "Sem direcao de retracao";
      return(false);
   }

   touchBarTime = iTime(_Symbol,_Period,signalShift);
   touchBandPrice = chosenSma;
   return(true);
}

void ResetScores()
{
   g_scoreSignals = 0;
   g_scoreWins = 0;
   g_scoreLosses = 0;
   g_scoreDraws = 0;
   g_binSessionProfit = 0.0;
   g_binSessionStaked = 0.0;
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
   return(NowMs() - g_lastUiRefreshMs >= SMA99200_UI_REFRESH_MS);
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

string BinaryMoneyText(double value)
{
   string sign = (value > 0.0 ? "+" : "");
   return("R$ " + sign + DoubleToString(value, 2));
}

string BinaryProfitLine()
{
   return("Lucro simulado: " + BinaryMoneyText(g_binSessionProfit));
}

string BinaryStakeSimLine()
{
   return("Entrada inicial: R$ " + DoubleToString(MathMax(0.01, InpBinaryBaseStake), 2) +
          "   Apostado: R$ " + DoubleToString(g_binSessionStaked, 2));
}

color BinaryProfitColor()
{
   if(g_binSessionProfit > 0.0) return(clrLime);
   if(g_binSessionProfit < 0.0) return(clrTomato);
   return(clrGainsboro);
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

void DeleteSMA99200Ui()
{
   int total = ObjectsTotal(0, 0, -1);
   for(int i = total - 1; i >= 0; i--)
   {
      string name = ObjectName(0, i, 0, -1);
      if(StringFind(name, "SMA99200_UI_") == 0)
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
   if(InpBinarySgMode != SMA99200_SG_WITH_LEVELS && InpBinarySgMode != SMA99200_SG_FULL_RECOVERY)
      return;
   int levelIndex = MathMax(0, displayLevel);
   EnsureBinaryMgmtLevelCountsSize();
   if(levelIndex >= ArraySize(g_binMgmtLevelCounts)) return;
   g_binMgmtLevelCounts[levelIndex]++;
}

void RegisterOpsMgmtLevelCount(int displayLevel)
{
   if(!OpsMgmtEnabled()) return;
   if(InpOpsSgMode != SMA99200_SG_WITH_LEVELS && InpOpsSgMode != SMA99200_SG_FULL_RECOVERY)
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
   // Igual ao robo: 1a mao do proximo nivel = metade do prejuizo acumulado das 1as maos.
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
      // FULL_RECOVERY e mao2/1mao: qualquer win zera o ciclo.
      if(InpBinarySgMode == SMA99200_SG_FULL_RECOVERY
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
      if(InpBinarySgMode == SMA99200_SG_SOROS_ONLY)
      {
         ResetBinaryMgmtCycle();
         return;
      }

      if(InpBinarySgMode == SMA99200_SG_FULL_RECOVERY)
      {
         // Soma o loss e na proxima tenta recuperar TUDO em 1 operacao (stake = prejuizo/payout).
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

      // Perda liquida do nivel = 1a mao daquele nivel (igual planilha/robo).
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
      // FULL_RECOVERY: win recupera tudo e volta a base (sem mao2).
      if(InpOpsSgMode == SMA99200_SG_FULL_RECOVERY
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
      if(InpOpsSgMode == SMA99200_SG_SOROS_ONLY)
      {
         ResetOpsMgmtCycle();
         return;
      }

      if(InpOpsSgMode == SMA99200_SG_FULL_RECOVERY)
      {
         // Soma o prejuizo e na proxima opera com lote para recuperar tudo no TP.
         double totalFailedRisk = g_opsMgmtLossSumMoney + stakeMoney;
         g_opsMgmtLossSumMoney = totalFailedRisk;
         if(g_opsMgmtLevel < OpsMgmtMaxLevels())
         {
            g_opsMgmtLevel++;
            g_opsMgmtHand = 1;
            // Guarda o valor a recuperar (lucro de TP alvo = prejuizo acumulado).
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

string SgModeText(ENUM_SMA99200_SG_MODE mode)
{
   if(mode == SMA99200_SG_SOROS_ONLY)
      return("Somente Soros M1/M2");
   if(mode == SMA99200_SG_FULL_RECOVERY)
      return("Recuperar tudo em 1 operacao");
   return("Com niveis M1/M2");
}

string BinaryMgmtStatusText()
{
   if(!BinaryMgmtEnabled())
      return("SG Binaria: OFF");
   string stakeText = DoubleToString(CurrentBinaryStake(), 2);
   string lossText = (g_binMgmtCycleHadLoss ? " | recuperacao" : "");
   string handMode = (InpBinarySingleHandRecovery ? " | 1 mao/nivel" : " | mao1/mao2");
   if(InpBinarySgMode == SMA99200_SG_SOROS_ONLY)
      return("Mao " + IntegerToString(g_binMgmtHand) + " | Stake $" + stakeText + " | sem niveis");
   if(InpBinarySgMode == SMA99200_SG_FULL_RECOVERY)
      return("Recup. total 1 op | Tentativa " + IntegerToString(g_binMgmtLevel) +
             " | Stake $" + stakeText +
             " | Acum $" + DoubleToString(g_binMgmtLossSumStake, 2) + lossText);
   return("Nivel " + IntegerToString(g_binMgmtLevel) + "/" + IntegerToString(BinaryMgmtMaxLevels()) +
          " | Mao " + IntegerToString(g_binMgmtHand) +
          " | Stake $" + stakeText +
          " | Payout " + DoubleToString(InpBinaryPayoutPercent, 0) + "%" +
          lossText + handMode);
}

string OpsMgmtStatusText()
{
   if(!OpsMgmtEnabled())
      return("SG Operacional: OFF");
   string nextLotText = (g_opsMgmtNextLots > 0.0 ? DoubleToString(g_opsMgmtNextLots, 2) : "base");
   string lossText = (g_opsMgmtCycleHadLoss ? " | recuperacao" : "");
   string handMode = (InpScalperSingleHandRecovery ? " | 1 mao/nivel" : "");
   string modeText = " | " + SgModeText(InpOpsSgMode);
   if(InpOpsSgMode == SMA99200_SG_SOROS_ONLY)
      return("Mao " + IntegerToString(g_opsMgmtHand) + " | Prox lote " + nextLotText + modeText);
   if(InpOpsSgMode == SMA99200_SG_FULL_RECOVERY)
      return("Recup. total 1 op | Tentativa " + IntegerToString(g_opsMgmtLevel) +
             " | Prox lote " + nextLotText +
             " | Acum $" + DoubleToString(g_opsMgmtLossSumMoney, 2) + lossText);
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
   return("sma99_200_m30_backtest_report_mt5_" + sym + "_" + tf + "_" + started + ".txt");
}

void WriteBacktestReportTxt()
{
   if(!ShouldWriteBacktestReport()) return;
   int handle = FileOpen(BacktestReportFileName(), FILE_WRITE | FILE_TXT | FILE_ANSI | FILE_COMMON);
   if(handle == INVALID_HANDLE)
   {
      Print("SMA99200 backtest: falha ao abrir relatorio erro=", IntegerToString(GetLastError()));
      return;
   }
   string firstDate = (g_backtestFirstResultTs > 0 ? TimeToString(g_backtestFirstResultTs, TIME_DATE) : "-");
   string lastDate = (g_backtestLastResultTs > 0 ? TimeToString(g_backtestLastResultTs, TIME_DATE) : "-");
   FileWrite(handle, "RELATORIO DE BACKTEST - SMA 99/200 RETRACAO M30 MT5 (OPCOES BINARIAS)");
   FileWrite(handle, "Ativo: " + _Symbol);
   FileWrite(handle, "Timeframe do grafico: " + GetTimeframeString());
   FileWrite(handle, "Fonte: " + InpSignalFonte);
   FileWrite(handle, "SMA proxima: " + IntegerToString(InpSmaFastPeriod));
   FileWrite(handle, "SMA lenta: " + IntegerToString(InpSmaSlowPeriod));
   FileWrite(handle, "Tipo: Opcoes binarias (sinal CALL/PUT + expiracao)");
   FileWrite(handle, "Modo de sinal: retracao SMA 99/200 + fechamento " + GetTimeframeString());
   FileWrite(handle, "Regra CALL: candle esticado de cima toca SMA e fecha -> CALL");
   FileWrite(handle, "Regra PUT: candle esticado de baixo toca SMA e fecha -> PUT");
   FileWrite(handle, "Tol. toque (pontos): " + IntegerToString(InpSmaTouchTolerancePoints));
   FileWrite(handle, "Candle esticado ATR mult: " + DoubleToString(InpMinCandleRangeAtrMult,2) + " | ATR periodo=" + IntegerToString(InpAtrPeriod));
   FileWrite(handle, "Corpo/range minimo: " + DoubleToString(InpMinBodyToRangeRatio,2));
   FileWrite(handle, "Exige aproximacao: " + string(InpRequireApproachTowardSma ? "ON" : "OFF"));
   FileWrite(handle, "Expiracao binaria (segundos): " + IntegerToString(EffectiveExpirySeconds()));
   FileWrite(handle, "Periodo analisado: " + firstDate + " ate " + lastDate);
   FileWrite(handle, "");
   FileWrite(handle, "RESUMO OPCOES BINARIAS");
   FileWrite(handle, "Wins: " + IntegerToString(g_scoreWins));
   FileWrite(handle, "Losses: " + IntegerToString(g_scoreLosses));
   FileWrite(handle, "Draws: " + IntegerToString(g_scoreDraws));
   FileWrite(handle, "Sinais: " + IntegerToString(g_scoreSignals));
   FileWrite(handle, "Assertividade: " + HitRateText(g_scoreWins, g_scoreLosses));
   FileWrite(handle, "Entrada inicial simulada (R$): " + DoubleToString(InpBinaryBaseStake, 2));
   FileWrite(handle, "Total apostado simulado (R$): " + DoubleToString(g_binSessionStaked, 2));
   FileWrite(handle, "Lucro/prejuizo simulado (R$): " + DoubleToString(g_binSessionProfit, 2));
   FileWrite(handle, "Gestao Soros/Gale binaria: " + string(InpEnableBinarySorosGale ? "ON" : "OFF"));
   FileWrite(handle, "Modo SG binaria: " + SgModeText(InpBinarySgMode));
   FileWrite(handle, "Niveis SG: " + IntegerToString(InpBinarySorosGaleLevels));
   FileWrite(handle, "Stake base: " + DoubleToString(InpBinaryBaseStake, 2));
   FileWrite(handle, "Payout SG (%): " + DoubleToString(InpBinaryPayoutPercent, 2));
   FileWrite(handle, "Recuperacao binaria em uma mao: " + string(InpBinarySingleHandRecovery ? "ON" : "OFF"));
   FileWrite(handle, "Regra SG: WIN mao1 -> mao2 (stake+lucro); WIN mao2 -> nivel 1; LOSS -> proximo nivel com metade do prejuizo acumulado");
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
          " | Acerto: " + HitRateText(g_scoreWins, g_scoreLosses) +
          " | Lucro: " + BinaryMoneyText(g_binSessionProfit) +
          " | Entrada: R$ " + DoubleToString(InpBinaryBaseStake, 2));
}

void RefreshChartUi()
{
   if(!InpEnableScorePanel)
   {
      DeleteSMA99200Ui();
      Comment("");
      return;
   }

   int leftX = InpUiAnchorX;
   int leftY = InpUiAnchorY;
   int leftW = 300;
   int rightX = 150;
   int rightY = 12;
   int rightW = 340;

   CreateUiLabelCorner("SMA99200_UI_TITLE", "SMA 99/200 Retracao M30 | CALL/PUT | " + GetTimeframeString(),
                       leftX, leftY, InpUiCorner, clrWhite, 10);

   int binaryY = leftY + 18;
   int binaryH = 78;
   CreateUiBoxCorner("SMA99200_UI_BINARY_BOX", leftX - 4, binaryY - 2, leftW, binaryH, InpUiCorner, GrayColor(20), clrDimGray);
   CreateUiLabelCorner("SMA99200_UI_BINARY_TITLE", "Placar - Opcoes Binarias", leftX + 4, binaryY + 2, InpUiCorner, clrWhite, 9);
   CreateUiLabelCorner("SMA99200_UI_BINARY_L1", ScoreLine1(g_scoreWins, g_scoreLosses), leftX + 8, binaryY + 18, InpUiCorner, clrWhite, 9);
   CreateUiLabelCorner("SMA99200_UI_BINARY_L2",
                       ScoreLine2(g_scoreDraws, g_scoreSignals) + "   Acerto: " + HitRateText(g_scoreWins, g_scoreLosses),
                       leftX + 8, binaryY + 32, InpUiCorner, clrGainsboro, 9);
   CreateUiLabelCorner("SMA99200_UI_BINARY_L3", BinaryProfitLine(), leftX + 8, binaryY + 46, InpUiCorner, BinaryProfitColor(), 9);
   CreateUiLabelCorner("SMA99200_UI_BINARY_L4", BinaryStakeSimLine(), leftX + 8, binaryY + 60, InpUiCorner, clrSilver, 8);

   int binSgRows = (BinaryMgmtEnabled()
                    && (InpBinarySgMode == SMA99200_SG_WITH_LEVELS || InpBinarySgMode == SMA99200_SG_FULL_RECOVERY)
                    ? MathMax(1, MgmtSummaryRowCount(g_binMgmtLevelCounts, 4)) : 0);
   int binSgH = 66 + (binSgRows * 12);
   int binSgY = binaryY + binaryH + 6;
   CreateUiBoxCorner("SMA99200_UI_BINARY_SG_BOX", leftX - 4, binSgY - 2, leftW, binSgH, InpUiCorner, GrayColor(24), clrSlateGray);
   CreateUiLabelCorner("SMA99200_UI_BINARY_SG_TITLE", "Gestao Soros/Gale - Niveis (Binaria)", leftX + 4, binSgY + 2, InpUiCorner, clrWhite, 9);
   CreateUiLabelCorner("SMA99200_UI_BINARY_SG_L1", BinaryMgmtStatusText(), leftX + 8, binSgY + 18, InpUiCorner, clrKhaki, 8);
   CreateUiLabelCorner("SMA99200_UI_BINARY_SG_L2",
                       (InpBinarySgMode == SMA99200_SG_FULL_RECOVERY
                        ? "LOSS soma prejuizo | proxima tenta recuperar tudo em 1 op"
                        : "WIN mao1->mao2 | WIN mao2->L1 | LOSS->prox nivel (1/2 prejuizo)"),
                       leftX + 8, binSgY + 32, InpUiCorner, clrLightSkyBlue, 8);
   CreateUiLabelCorner("SMA99200_UI_BINARY_SG_L3",
                       "Topo nivel: L" + IntegerToString(g_binMgmtHighestLevel) +
                       " | Acum. falhas: $" + DoubleToString(g_binMgmtLossSumStake, 2),
                       leftX + 8, binSgY + 46, InpUiCorner, clrSilver, 8);
   for(int row = 0; row < binSgRows && row < 16; row++)
   {
      CreateUiLabelCorner("SMA99200_UI_BINARY_SG_R" + IntegerToString(row),
                          MgmtLevelSummaryText(g_binMgmtLevelCounts, row * 4, 4),
                          leftX + 8, binSgY + 58 + (row * 12), InpUiCorner, clrPaleGreen, 8);
   }
   for(int clearRow = binSgRows; clearRow < 16; clearRow++)
      ObjectDelete(0, "SMA99200_UI_BINARY_SG_R" + IntegerToString(clearRow));

   int statusY = binSgY + binSgH + 6;
   int statusH = 46;
   CreateUiBoxCorner("SMA99200_UI_STATUS_BOX", leftX - 4, statusY - 2, leftW, statusH, InpUiCorner, GrayColor(18), clrDimGray);
   CreateUiLabelCorner("SMA99200_UI_STATUS_L1", "Status: " + g_lastStatus, leftX + 4, statusY + 4, InpUiCorner, clrSilver, 8);
   CreateUiLabelCorner("SMA99200_UI_STATUS_L2", "Pendencia: " + string(g_pendingActive ? "SIM" : "NAO"), leftX + 4, statusY + 18, InpUiCorner, clrSilver, 8);
   CreateUiLabelCorner("SMA99200_UI_STATUS_L3", "Bloqueio: " + g_lastBlockReason, leftX + 4, statusY + 32, InpUiCorner, clrSilver, 8);

   int backtestY = statusY + statusH + 6;
   if(MQLInfoInteger(MQL_TESTER) != 0)
   {
      int backtestH = 50;
      CreateUiBoxCorner("SMA99200_UI_BACKTEST_BOX", leftX - 4, backtestY - 2, leftW, backtestH, InpUiCorner, GrayColor(16), clrDarkGoldenrod);
      CreateUiLabelCorner("SMA99200_UI_BACKTEST_TITLE", "Relatorio Backtest", leftX + 4, backtestY + 2, InpUiCorner, clrWhite, 9);
      CreateUiLabelCorner("SMA99200_UI_BACKTEST_L1", BacktestUiSummaryText(), leftX + 8, backtestY + 18, InpUiCorner, clrWheat, 8);
      CreateUiLabelCorner("SMA99200_UI_BACKTEST_L2", "Arquivo: " + BacktestReportFileName(), leftX + 8, backtestY + 32, InpUiCorner, clrWheat, 8);
   }
   else
   {
      ObjectDelete(0, "SMA99200_UI_BACKTEST_BOX");
      ObjectDelete(0, "SMA99200_UI_BACKTEST_TITLE");
      ObjectDelete(0, "SMA99200_UI_BACKTEST_L1");
      ObjectDelete(0, "SMA99200_UI_BACKTEST_L2");
   }

   int opsSgRows = (OpsMgmtEnabled()
                    && (InpOpsSgMode == SMA99200_SG_WITH_LEVELS || InpOpsSgMode == SMA99200_SG_FULL_RECOVERY)
                    ? MathMax(1, MgmtSummaryRowCount(g_opsMgmtLevelCounts, 4)) : 0);
   int opsH = 92 + (opsSgRows * 12);
   CreateUiBoxCorner("SMA99200_UI_OPS_BOX", rightX, rightY, rightW, opsH, CORNER_RIGHT_UPPER, GrayColor(20), clrDimGray);
   CreateUiLabelCorner("SMA99200_UI_OPS_TITLE", "Opcional TP/SL (nao e binario)", rightX + 6, rightY + 2, CORNER_RIGHT_UPPER, clrWhite, 9);
   CreateUiLabelCorner("SMA99200_UI_OPS_L1", ScoreLine1(g_opsScoreWins, g_opsScoreLosses), rightX + 10, rightY + 18, CORNER_RIGHT_UPPER, clrWhite, 9);
   CreateUiLabelCorner("SMA99200_UI_OPS_L2", ScoreLine2(g_opsScoreDraws, g_opsScoreSignals) + "   Hit: " + HitRateText(g_opsScoreWins, g_opsScoreLosses),
                       rightX + 10, rightY + 32, CORNER_RIGHT_UPPER, clrGainsboro, 9);
   CreateUiLabelCorner("SMA99200_UI_OPS_L3", "Max loss seq.: " + IntegerToString(g_opsMaxLossStreak), rightX + 10, rightY + 46, CORNER_RIGHT_UPPER, clrOrange, 9);
   CreateUiLabelCorner("SMA99200_UI_OPS_L4", OpsMgmtStatusText(), rightX + 10, rightY + 60, CORNER_RIGHT_UPPER, clrKhaki, 8);
   for(int opsRow = 0; opsRow < opsSgRows && opsRow < 16; opsRow++)
   {
      CreateUiLabelCorner("SMA99200_UI_OPS_SG_R" + IntegerToString(opsRow),
                          MgmtLevelSummaryText(g_opsMgmtLevelCounts, opsRow * 4, 4),
                          rightX + 10, rightY + 74 + (opsRow * 12), CORNER_RIGHT_UPPER, clrPaleGreen, 8);
   }
   for(int clearOpsRow = opsSgRows; clearOpsRow < 16; clearOpsRow++)
      ObjectDelete(0, "SMA99200_UI_OPS_SG_R" + IntegerToString(clearOpsRow));
   CreateUiLabelCorner("SMA99200_UI_OPS_INFO",
                       "Modo: " + string(InpEnableScalperMode ? "ON" : "OFF") +
                       " | TP " + IntegerToString(MathMax(1, InpScalperTakeProfitPoints)) +
                       " | SL " + IntegerToString(MathMax(1, InpScalperStopLossPoints)) +
                       " | SG " + string(InpEnableScalperSorosGale ? "ON" : "OFF"),
                       rightX + 10, rightY + 74 + (opsSgRows * 12), CORNER_RIGHT_UPPER, clrSilver, 8);

   int opsSgY = rightY + opsH + 6;
   int opsSgBoxH = 66;
   CreateUiBoxCorner("SMA99200_UI_OPS_SG_BOX", rightX, opsSgY, rightW, opsSgBoxH, CORNER_RIGHT_UPPER, GrayColor(24), clrSlateGray);
   CreateUiLabelCorner("SMA99200_UI_OPS_SG_TITLE", "Gestao Soros/Gale - Operacional", rightX + 6, opsSgY + 2, CORNER_RIGHT_UPPER, clrWhite, 9);
   CreateUiLabelCorner("SMA99200_UI_OPS_SG_L1", SgModeText(InpOpsSgMode), rightX + 10, opsSgY + 18, CORNER_RIGHT_UPPER, clrLightSkyBlue, 8);
   CreateUiLabelCorner("SMA99200_UI_OPS_SG_L2", "Topo nivel: L" + IntegerToString(g_opsMgmtHighestLevel) +
                       " | Maior lote: " + DoubleToString(g_opsMgmtHighestLots, 2),
                       rightX + 10, opsSgY + 32, CORNER_RIGHT_UPPER, clrPaleGreen, 8);
   CreateUiLabelCorner("SMA99200_UI_OPS_SG_L3", "Prox lote: " + (g_opsMgmtNextLots > 0.0 ? DoubleToString(g_opsMgmtNextLots, 2) : "base"),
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
   return(EnsureHandles() && g_scalperAtrHandle != INVALID_HANDLE);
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
   if(CopyBuffer(g_scalperAtrHandle,0,atrShift,1,atrBuf) != 1) return;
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

   // 1) Entrada base: lote fixo OU risco em USD (nunca os dois ao mesmo tempo).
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
      if(InpEnableLog)
         Print("SMA99200 lote: modo risco USD ativo (lote fixo ignorado). volume=",
               DoubleToString(volume, 2), " riscoUSD=", DoubleToString(InpScalperStopLossUsd, 2),
               " SL_pts=", IntegerToString(slPoints));
   }
   else
   {
      volume = NormalizeScalperLots(InpScalperLots);
      if(InpEnableLog)
         Print("SMA99200 lote: usando lote fixo=", DoubleToString(volume, 2));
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

   // 2) Sem prejuizo acumulado: mantem o lote base (fixo ou risco USD).
   if(g_opsMgmtNextRiskMoney <= 0.0)
   {
      g_opsMgmtNextLots = volume;
      return(true);
   }

   // 3) Com recuperacao ativa: recalcula lote pelo alvo de recuperacao.
   if(InpOpsSgMode == SMA99200_SG_FULL_RECOVERY)
   {
      // Prejuizo acumulado deve ser recuperado no TP desta unica operacao.
      if(tpPoints > 0 && profitPerPointLot > 0.0)
      {
         volume = NormalizeScalperLots(g_opsMgmtNextRiskMoney / (tpPoints * profitPerPointLot));
         expectedTpMoney = tpPoints * profitPerPointLot * volume;
         expectedSlMoney = (slPoints > 0 && lossPerPointLot > 0.0 ? slPoints * lossPerPointLot * volume : 0.0);
         g_opsMgmtNextLots = volume;
         if(InpEnableLog)
            Print("SMA99200 lote FULL_RECOVERY: recuperar=", DoubleToString(g_opsMgmtNextRiskMoney, 2),
                  " volume=", DoubleToString(volume, 2), " TP_pts=", IntegerToString(tpPoints));
         return(true);
      }
   }

   // Demais modos SG: risco alvo em dinheiro no SL.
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
   if(InpEnableLog)
      Print("SMA99200 lote SG: riscoAlvo=", DoubleToString(g_opsMgmtNextRiskMoney, 2),
            " volume=", DoubleToString(volume, 2));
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
      if((long)PositionGetInteger(POSITION_MAGIC) != SMA99200_SCALPER_MAGIC) continue;
      ArrayResize(tickets, count + 1);
      tickets[count] = ticket;
      count++;
   }
   if(count <= 0) return(true);
   g_trade.SetExpertMagicNumber(SMA99200_SCALPER_MAGIC);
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
      if((long)PositionGetInteger(POSITION_MAGIC) != SMA99200_SCALPER_MAGIC) continue;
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
      if(InpScalperOppositeSignalMode == SMA99200_SCALPER_OPPOSITE_IGNORE) return(false);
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
   g_trade.SetExpertMagicNumber(SMA99200_SCALPER_MAGIC);
   g_trade.SetDeviationInPoints(20);
   g_trade.SetTypeFillingBySymbol(_Symbol);
   string comment = "SMA99200 Scalper TP sig=" + signalDir;
   bool sent = (dir == "call" ? g_trade.Buy(volume, _Symbol, price, sl, tp, comment) : g_trade.Sell(volume, _Symbol, price, sl, tp, comment));
   if(!sent) return(false);
   if(OpsMgmtEnabled())
      SetOpsMgmtPendingEntry(expectedSlMoney, expectedTpMoney, volume, g_opsMgmtLevel, g_opsMgmtHand);
   if(InpEnableLog)
      Print("SMA99200 ops aberto: dir=", dir, " lot=", DoubleToString(volume, 2), " key=", signalKey);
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

   // Placar financeiro simulado com a gestao (entrada inicial configuravel).
   if(resultNorm == "win" || resultNorm == "loss")
   {
      g_binSessionStaked = RoundBinaryMoney(g_binSessionStaked + stakeUsed);
      double tradePnL = (resultNorm == "win" ? profitStake : -stakeUsed);
      g_binSessionProfit = RoundBinaryMoney(g_binSessionProfit + tradePnL);
   }

   AdvanceBinaryMgmtFromResult(resultNorm, stakeUsed, profitStake);
   BacktestRegisterBinaryResult(resultNorm, resultTs);
}

string ResolveHistoricalResult(string direction,int signalShift)
{
   if(signalShift < 1) return("unknown");
   int tfSeconds = PeriodSeconds(_Period);
   if(tfSeconds <= 0) tfSeconds = 60;
   int expiryBars = (int)MathCeil((double)EffectiveExpirySeconds() / (double)tfSeconds);
   expiryBars = MathMax(1,expiryBars);
   int resultShift = signalShift - expiryBars;
   if(resultShift < 0) return("unknown");
   double entryPrice = iClose(_Symbol,_Period,signalShift);
   double closePrice = iClose(_Symbol,_Period,resultShift);
   if(entryPrice <= 0.0 || closePrice <= 0.0) return("unknown");
   double diff = (NormalizeDirection(direction) == "call" ? (closePrice - entryPrice) : (entryPrice - closePrice));
   if(diff > 0.0) return("win");
   if(diff < 0.0) return("loss");
   return("draw");
}

void DrawSignal(string direction,datetime signalBarTime,double anchorPrice,string resultValue)
{
   if(!InpDrawSignals || signalBarTime <= 0 || anchorPrice <= 0.0) return;
   string dir = NormalizeDirection(direction);
   string suffix = (dir == "call" ? "_CALL" : "_PUT");
   string arrowName = "SMA99200_SIG_" + IntegerToString((int)signalBarTime) + suffix;
   if(ObjectFind(0,arrowName) < 0)
      ObjectCreate(0,arrowName,OBJ_ARROW,0,signalBarTime,anchorPrice);
   ObjectSetInteger(0,arrowName,OBJPROP_ARROWCODE,(dir == "call" ? 233 : 234));
   ObjectSetInteger(0,arrowName,OBJPROP_COLOR,(dir == "call" ? InpCallColor : InpPutColor));
   ObjectSetInteger(0,arrowName,OBJPROP_WIDTH,1);
   ObjectSetInteger(0,arrowName,OBJPROP_HIDDEN,false);
   ObjectSetInteger(0,arrowName,OBJPROP_SELECTABLE,false);

   string labelName = "SMA99200_LBL_" + IntegerToString((int)signalBarTime) + suffix;
   if(ObjectFind(0,labelName) < 0)
      ObjectCreate(0,labelName,OBJ_TEXT,0,signalBarTime,anchorPrice);
   double offset = 14 * g_point;
   ObjectMove(0,labelName,0,signalBarTime,(dir == "call" ? anchorPrice - offset : anchorPrice + offset));
   ObjectSetString(0,labelName,OBJPROP_TEXT,StringFormat("SMA 99/200 %s %s",ToUpperText(dir),ToUpperText(resultValue)));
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
      if(StringFind(name,"SMA99200_") == 0)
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
   headers += "X-Client: mt5-sma99-200-m30\r\n";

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
      json += ",\"stake\":" + DoubleToString(CurrentBinaryStake(), 2);
      json += ",\"sg_level\":" + IntegerToString(g_binMgmtLevel);
      json += ",\"sg_hand\":" + IntegerToString(g_binMgmtHand);
      json += ",\"sg_max_levels\":" + IntegerToString(BinaryMgmtMaxLevels());
      json += ",\"sg_payout_percent\":" + DoubleToString(InpBinaryPayoutPercent, 2);
   }
   if(levelPrice > 0.0)
      json += ",\"level_price\":" + DoubleToString(levelPrice,_Digits);
   if(touchBarTime > 0)
      json += ",\"touch_bar_ts\":" + IntegerToString((int)touchBarTime);
   json += ",\"pattern\":\"sma99_200_m30_binary\"";
   json += ",\"market_type\":\"binary_options\"";
   json += ",\"expiry_minutes\":" + IntegerToString(MathMax(1, EffectiveExpirySeconds() / 60));
   json += ",\"level_disarmed\":true";
   json += "}";
   return(PostSignalJson(json,"Sinal SMA 99/200 Retracao M30"));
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
   return(PostSignalJson(json,"Resultado SMA 99/200 Retracao M30"));
}

void BackfillHistory()
{
   DeleteVisuals();
   ResetScores();
   int maxShift = MathMin(Bars(_Symbol,_Period) - 2, MathMax(50,InpBackfillBars));
   for(int shift = maxShift; shift >= 1; shift--)
   {
      string direction = "";
      datetime touchBarTime = 0;
      double touchBandPrice = 0.0;
      string blockReason = "";
      if(!EvaluateSignalCandidate(shift,direction,touchBarTime,touchBandPrice,blockReason))
         continue;

      string resultValue = ResolveHistoricalResult(direction,shift);
      double anchorPrice = (NormalizeDirection(direction) == "call" ? iLow(_Symbol,_Period,shift) : iHigh(_Symbol,_Period,shift));
      DrawSignal(direction,iTime(_Symbol,_Period,shift),anchorPrice,resultValue);
      datetime resultTs = HistoricalSignalTimestamp(shift) + EffectiveExpirySeconds();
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
   SendSignalToPanel(direction,signalTs,signalKey,touchBandPrice,touchBarTime);
   if(InpEnableScalperMode)
      TryOpenScalperTrade(direction, signalKey);
   g_pendingActive = true;
   g_pendingIsCall = (NormalizeDirection(direction) == "call");
   g_pendingEntryPrice = iClose(_Symbol,_Period,1);
   g_pendingSignalBarTime = signalBarTime;
   g_pendingSignalTs = signalTs;
   g_pendingExpiryTs = signalTs + EffectiveExpirySeconds();
   g_pendingSignalKey = signalKey;
   g_lastLiveSignalBarTime = signalBarTime;
   g_lastStatus = "Sinal binario " + ToUpperText(direction) + " enviado (exp " + IntegerToString(EffectiveExpirySeconds()/60) + "m)";
   g_lastBlockReason = "-";
   if(InpEnableLog)
      Print("SMA99200 BINARIA: ", ToUpperText(direction),
            " apos retracao ", GetTimeframeString(), " em ",TimeToString(signalBarTime,TIME_DATE|TIME_MINUTES),
            " expiracao=", IntegerToString(EffectiveExpirySeconds()), "s key=",signalKey);
   RefreshChartUi();
}

void ResolvePendingSignal()
{
   if(!g_pendingActive) return;
   datetime now = TimeCurrent();
   if(g_pendingExpiryTs > 0 && now < g_pendingExpiryTs) return;
   double closePrice = iClose(_Symbol,_Period,0);
   if(closePrice <= 0.0 || g_pendingEntryPrice <= 0.0) return;

   string direction = (g_pendingIsCall ? "call" : "put");
   string resultValue = "draw";
   double diff = (g_pendingIsCall ? (closePrice - g_pendingEntryPrice) : (g_pendingEntryPrice - closePrice));
   if(diff > 0.0) resultValue = "win";
   else if(diff < 0.0) resultValue = "loss";

   ApplyResultToScores(resultValue,now);
   SendResultToPanel(direction,g_pendingSignalTs,g_pendingSignalKey,resultValue,closePrice,now);
   g_lastStatus = "Ultimo resultado: " + ToUpperText(resultValue);
   g_pendingActive = false;
   g_pendingEntryPrice = 0.0;
   g_pendingSignalBarTime = 0;
   g_pendingSignalTs = 0;
   g_pendingExpiryTs = 0;
   g_pendingSignalKey = "";
   if(InpEnableLog)
      Print("SMA99200: resultado ",ToUpperText(resultValue)," fechado em ",_Symbol," dir=",direction);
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
   if((long)HistoryDealGetInteger(trans.deal, DEAL_MAGIC) != SMA99200_SCALPER_MAGIC)
      return;

   ENUM_DEAL_ENTRY entry = (ENUM_DEAL_ENTRY)HistoryDealGetInteger(trans.deal, DEAL_ENTRY);
   string comment = HistoryDealGetString(trans.deal, DEAL_COMMENT);
   ulong positionId = (ulong)HistoryDealGetInteger(trans.deal, DEAL_POSITION_ID);

   if(entry == DEAL_ENTRY_IN)
   {
      if(StringFind(comment, "SMA99200 Scalper TP") >= 0)
      {
         TrackOpsTpPosition(positionId);
         RegisterOpsMgmtTrackedPosition(positionId);
      }
      return;
   }

   if(entry != DEAL_ENTRY_OUT && entry != DEAL_ENTRY_OUT_BY)
      return;

   bool isOpsPosition = (StringFind(comment, "SMA99200 Scalper TP") >= 0);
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
   // Avalia somente a vela que ACABOU de fechar (shift=1).
   if(!g_pendingActive && EvaluateSignalCandidate(1,direction,touchBarTime,touchBandPrice,blockReason))
   {
      datetime signalBarTime = iTime(_Symbol,_Period,1);
      if(signalBarTime != g_lastLiveSignalBarTime)
         TriggerLiveSignal(direction,touchBarTime,touchBandPrice);
   }
   else if(blockReason != "")
   {
      g_lastStatus = "Aguardando retracao SMA";
      g_lastBlockReason = blockReason;
      if(InpEnableLog)
         Print("SMA99200: sem sinal apos fechamento ",GetTimeframeString()," em ",_Symbol," motivo=",blockReason);
   }
   RefreshChartUi();
}

int OnInit()
{
   g_point = SymbolInfoDouble(_Symbol,SYMBOL_POINT);
   if(g_point <= 0.0) g_point = _Point;
   if(InpWarnIfNotM30 && _Period != PERIOD_M30)
      Print("SMA99200 AVISO: timeframe preferencial e M30; grafico atual=", GetTimeframeString(),
            " (EA continua ativo).");
   if(!EnsureHandles())
   {
      Print("SMA99200: falha ao criar handles dos indicadores.");
      return(INIT_FAILED);
   }
   _AttachChartIndicatorsIfNeeded();
   if(InpBackfillOnInit)
      BackfillHistory();
   g_lastClosedBarTime = iTime(_Symbol,_Period,1);
   g_lastStatus = "Aguardando retracao SMA 99/200";
   g_lastBlockReason = "Opcoes binarias " + GetTimeframeString()
                       + ": candle esticado toca SMA 99/200 -> CALL/PUT (retracao)";
   Print("SMA99200: iniciado em ", GetTimeframeString(),
         " | SMA ", IntegerToString(InpSmaFastPeriod), "/", IntegerToString(InpSmaSlowPeriod),
         " | expiracao=", IntegerToString(EffectiveExpirySeconds()), "s");
   RefreshChartUi();
   return(INIT_SUCCEEDED);
}

void OnDeinit(const int reason)
{
   DeleteSMA99200Ui();
   Comment("");
   if(g_smaFastHandle != INVALID_HANDLE) IndicatorRelease(g_smaFastHandle);
   if(g_smaSlowHandle != INVALID_HANDLE) IndicatorRelease(g_smaSlowHandle);
   if(g_atrHandle != INVALID_HANDLE) IndicatorRelease(g_atrHandle);
   if(g_scalperAtrHandle != INVALID_HANDLE && !g_scalperAtrShared)
      IndicatorRelease(g_scalperAtrHandle);
   g_smaFastHandle = INVALID_HANDLE;
   g_smaSlowHandle = INVALID_HANDLE;
   g_atrHandle = INVALID_HANDLE;
   g_scalperAtrHandle = INVALID_HANDLE;
   g_scalperAtrShared = false;
}

void OnTick()
{
   if(!EnsureHandles())
      return;
   _AttachChartIndicatorsIfNeeded();
   ResolvePendingSignal();

   datetime currentClosedBarTime = iTime(_Symbol,_Period,1);
   if(currentClosedBarTime > 0 && currentClosedBarTime != g_lastClosedBarTime)
   {
      // Nova vela do grafico abriu => a anterior fechou: so agora pode gerar sinal.
      g_lastClosedBarTime = currentClosedBarTime;
      ProcessNewClosedBar();
   }
   else
   {
      // Durante a vela aberta: mostra candle esticado em formacao em direcao a SMA.
      UpdateFormingCrossStatus();
   }
   UpdateChartComment();
}
