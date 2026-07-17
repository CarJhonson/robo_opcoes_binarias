#property copyright "Copyright 2026, GC Softwares"
#property link      "https://gcsoftwares.com"
#property version   "1.00"
#property strict
#property description "EA MT5 da estrategia do quadrante M5 -> M1"

#define QD_OUTCOME_PENDING  99
#define QD_OUTCOME_LOSS    -1
#define QD_OUTCOME_DRAW     0
#define QD_OUTCOME_WIN      1
#define QD_REGIME_LATERAL   0
#define QD_REGIME_UPTREND   1
#define QD_REGIME_DOWNTREND -1

input string InpApiUrl = "https://gcsoftwares.com/api/signals";
input string InpBearerToken = "wcClv0vHJmGSXTuDBJOAJXMj7EKg0lDP9kVwKzu9KUAGp4o3IyjBGhXjWgGG66oC";
input string InpRobotId = "demo";
input string InpSignalFonte = "quadrante";
input bool   InpEnableLog = true;
input bool   InpVerboseSignals = true;
input bool   InpEnableSignalAlert = true;
input bool   InpEnableSignalSound = true;
input string InpSignalSoundFile = "alert.wav";
input bool   InpEnablePanelSignal = false;
input bool   InpEnableChartUi = true;
input int    InpUiCorner = 0;
input int    InpUiX = 10;
input int    InpUiY = 20;
input bool   InpEnableTrendFilter = false;      // modo regime: lateral = todos os sinais | tendencia = apenas a favor
input int    InpTrendMAPeriod = 20;
input int    InpTrendLookbackBars = 20;
input int    InpTrendMinAlignedBars = 14;
input double InpTrendSlopeMinPoints = 10.0;
input int    InpGuideEntryMinute = 3;          // 1..5 contando a partir da proxima vela M1 apos a guia
input bool   InpEnableRetryOnLoss = true;      // reentrada na vela seguinte se der loss
input int    InpStatsWindowLong = 20;
input int    InpGuideCyclesToDraw = 30;
input color  InpGuideLineColor = clrDodgerBlue;
input color  InpGuideBullColor = clrLimeGreen;
input color  InpGuideBearColor = clrTomato;
input bool   InpDrawGuideLabels = true;
input bool   InpDrawSignalArrows = true;
input int    InpArrowCodeBuy = 233;
input int    InpArrowCodeSell = 234;
input int    InpArrowOffsetPoints = 12;

struct QuadranteCycle
{
   datetime guideTime;
   datetime cycleStartTime;
   datetime entry1Time;
   datetime entry2Time;
   bool     guideBull;
   bool     guideDoji;
   int      entryDirection;
   bool     entry1Closed;
   bool     entry2Closed;
   int      entry1Result;
   int      entry2Result;
   int      finalResult;
   int      attemptsUsed;
   bool     complete;
   bool     trendAllowed;
   int      trendAlignedBars;
   int      marketRegime;
   double   trendSlopePoints;
};

datetime g_lastSeenM1BarTime = 0;
datetime g_lastAlertBarTime = 0;
string   g_lastAlertKey = "";
bool     g_panelSignalEnabled = false;
bool     g_trendFilterEnabled = false;
int      g_trendMaHandle = INVALID_HANDLE;

string _UiName(string suffix)
{
   return("QD_UI_" + suffix);
}

string _ObjName(string suffix)
{
   return("QD_" + suffix);
}

void _CreateRectLabel(string name, int x, int y, int w, int h, color bg)
{
   if(ObjectFind(0, name) < 0)
      ObjectCreate(0, name, OBJ_RECTANGLE_LABEL, 0, 0, 0);
   ObjectSetInteger(0, name, OBJPROP_CORNER, InpUiCorner);
   ObjectSetInteger(0, name, OBJPROP_XDISTANCE, x);
   ObjectSetInteger(0, name, OBJPROP_YDISTANCE, y);
   ObjectSetInteger(0, name, OBJPROP_XSIZE, w);
   ObjectSetInteger(0, name, OBJPROP_YSIZE, h);
   ObjectSetInteger(0, name, OBJPROP_BGCOLOR, bg);
   ObjectSetInteger(0, name, OBJPROP_COLOR, clrDimGray);
   ObjectSetInteger(0, name, OBJPROP_BORDER_TYPE, BORDER_FLAT);
   ObjectSetInteger(0, name, OBJPROP_HIDDEN, false);
   ObjectSetInteger(0, name, OBJPROP_SELECTABLE, false);
   ObjectSetInteger(0, name, OBJPROP_SELECTED, false);
}

void _CreateLabel(string name, string text, int x, int y, color c, int fontSize)
{
   if(ObjectFind(0, name) < 0)
      ObjectCreate(0, name, OBJ_LABEL, 0, 0, 0);
   ObjectSetInteger(0, name, OBJPROP_CORNER, InpUiCorner);
   ObjectSetInteger(0, name, OBJPROP_XDISTANCE, x);
   ObjectSetInteger(0, name, OBJPROP_YDISTANCE, y);
   ObjectSetString(0, name, OBJPROP_TEXT, text);
   ObjectSetInteger(0, name, OBJPROP_COLOR, c);
   ObjectSetInteger(0, name, OBJPROP_FONTSIZE, fontSize);
   ObjectSetInteger(0, name, OBJPROP_HIDDEN, false);
   ObjectSetInteger(0, name, OBJPROP_SELECTABLE, false);
   ObjectSetInteger(0, name, OBJPROP_SELECTED, false);
}

void _CreateButton(string name, string text, int x, int y, int w, int h, color bg, color fg)
{
   if(ObjectFind(0, name) < 0)
      ObjectCreate(0, name, OBJ_BUTTON, 0, 0, 0);
   ObjectSetInteger(0, name, OBJPROP_CORNER, InpUiCorner);
   ObjectSetInteger(0, name, OBJPROP_XDISTANCE, x);
   ObjectSetInteger(0, name, OBJPROP_YDISTANCE, y);
   ObjectSetInteger(0, name, OBJPROP_XSIZE, w);
   ObjectSetInteger(0, name, OBJPROP_YSIZE, h);
   ObjectSetString(0, name, OBJPROP_TEXT, text);
   ObjectSetInteger(0, name, OBJPROP_BGCOLOR, bg);
   ObjectSetInteger(0, name, OBJPROP_COLOR, fg);
   ObjectSetInteger(0, name, OBJPROP_BORDER_COLOR, clrDimGray);
   ObjectSetInteger(0, name, OBJPROP_HIDDEN, false);
   ObjectSetInteger(0, name, OBJPROP_SELECTABLE, false);
   ObjectSetInteger(0, name, OBJPROP_SELECTED, false);
}

void _DeleteObjectsByPrefix(string prefix)
{
   int total = ObjectsTotal(0, -1, -1);
   for(int i = total - 1; i >= 0; i--)
   {
      string name = ObjectName(0, i, -1, -1);
      if(StringFind(name, prefix) == 0)
         ObjectDelete(0, name);
   }
}

bool _IsM1Chart()
{
   return(_Period == PERIOD_M1);
}

string _DirectionLabel(int direction)
{
   return(direction > 0 ? "COMPRA" : "VENDA");
}

string _GuideLabel(bool guideBull, bool guideDoji)
{
   if(guideDoji)
      return("GUIA DOJI");
   return(guideBull ? "GUIA COMPRA" : "GUIA VENDA");
}

string _OutcomeLabel(int outcome)
{
   if(outcome == QD_OUTCOME_WIN) return("WIN");
   if(outcome == QD_OUTCOME_LOSS) return("LOSS");
   if(outcome == QD_OUTCOME_DRAW) return("DRAW");
   return("PENDENTE");
}

bool _EnsureTrendMaHandle()
{
   if(g_trendMaHandle != INVALID_HANDLE)
      return(true);

   g_trendMaHandle = iMA(_Symbol, PERIOD_M1, MathMax(2, InpTrendMAPeriod), 0, MODE_EMA, PRICE_CLOSE);
   if(g_trendMaHandle == INVALID_HANDLE)
   {
      if(InpEnableLog)
         Print("Quadrante: falha ao criar media movel de tendencia. erro=", GetLastError());
      return(false);
   }
   return(true);
}

bool _GetTrendMaValue(int shift, double &value)
{
   value = 0.0;
   if(!_EnsureTrendMaHandle())
      return(false);

   double buffer[];
   if(CopyBuffer(g_trendMaHandle, 0, shift, 1, buffer) != 1)
      return(false);
   value = buffer[0];
   return(true);
}

string _MarketRegimeLabel(int regime)
{
   if(regime == QD_REGIME_UPTREND)
      return("TENDENCIA ALTA");
   if(regime == QD_REGIME_DOWNTREND)
      return("TENDENCIA BAIXA");
   return("LATERAL");
}

bool _DetectMarketRegime(datetime entryBarTime, int &regime, int &alignedBars, double &slopePoints)
{
   regime = QD_REGIME_LATERAL;
   alignedBars = 0;
   slopePoints = 0.0;

   const int lookback = MathMax(5, InpTrendLookbackBars);
   const int minAligned = MathMax(1, MathMin(lookback, InpTrendMinAlignedBars));
   int entryShift = iBarShift(_Symbol, PERIOD_M1, entryBarTime, false);
   if(entryShift < 0)
      return(false);

   double maRecent = 0.0;
   double maOld = 0.0;
   if(!_GetTrendMaValue(entryShift + 1, maRecent))
      return(false);
   if(!_GetTrendMaValue(entryShift + lookback, maOld))
      return(false);

   int bullAligned = 0;
   int bearAligned = 0;
   for(int i = 1; i <= lookback; i++)
   {
      int shift = entryShift + i;
      double closeValue = iClose(_Symbol, PERIOD_M1, shift);
      double maValue = 0.0;
      if(closeValue <= 0.0 || !_GetTrendMaValue(shift, maValue))
         return(false);

      if(closeValue > maValue)
         bullAligned++;
      else if(closeValue < maValue)
         bearAligned++;
   }

   slopePoints = (maRecent - maOld) / _Point;
   if(maRecent > maOld && bullAligned >= minAligned && slopePoints >= InpTrendSlopeMinPoints)
   {
      regime = QD_REGIME_UPTREND;
      alignedBars = bullAligned;
      return(true);
   }
   if(maRecent < maOld && bearAligned >= minAligned && slopePoints <= -InpTrendSlopeMinPoints)
   {
      regime = QD_REGIME_DOWNTREND;
      alignedBars = bearAligned;
      return(true);
   }

   alignedBars = MathMax(bullAligned, bearAligned);
   regime = QD_REGIME_LATERAL;
   return(true);
}

bool _TrendFilterPasses(datetime entryBarTime, int direction, int &regime, int &alignedBars, double &slopePoints)
{
   regime = QD_REGIME_LATERAL;
   alignedBars = 0;
   slopePoints = 0.0;
   if(!g_trendFilterEnabled)
      return(true);
   if(!_DetectMarketRegime(entryBarTime, regime, alignedBars, slopePoints))
      return(false);
   if(regime == QD_REGIME_LATERAL)
      return(true);
   if(regime == QD_REGIME_UPTREND)
      return(direction > 0);
   if(regime == QD_REGIME_DOWNTREND)
      return(direction < 0);
   return(true);
}

int _GuideEntryMinuteClamped()
{
   return(MathMax(1, MathMin(5, InpGuideEntryMinute)));
}

string _EntryCandleLabel()
{
   return(IntegerToString(_GuideEntryMinuteClamped()) + "a vela");
}

string _Trim(string s)
{
   StringTrimLeft(s);
   StringTrimRight(s);
   return(s);
}

string _ToUpper(string s)
{
   int n = StringLen(s);
   for(int i = 0; i < n; i++)
   {
      int c = StringGetCharacter(s, i);
      if(c >= 97 && c <= 122)
         StringSetCharacter(s, i, (ushort)(c - 32));
   }
   return(s);
}

string _ToLower(string s)
{
   int n = StringLen(s);
   for(int i = 0; i < n; i++)
   {
      int c = StringGetCharacter(s, i);
      if(c >= 65 && c <= 90)
         StringSetCharacter(s, i, (ushort)(c + 32));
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
   while(StringLen(t) > 2 && StringSubstr(t, StringLen(t) - 2, 2) == "XX")
      t = StringSubstr(t, 0, StringLen(t) - 2);
   return(t);
}

string _NormalizeDirection(string direction)
{
   string d = _ToUpper(_Trim(direction));
   if(d == "CALL" || d == "BUY" || d == "UP")
      return("call");
   if(d == "PUT" || d == "SELL" || d == "DOWN")
      return("put");
   return("unknown");
}

string _NormalizeTf(string tf)
{
   string t = _ToUpper(_Trim(tf));
   if(t == "") return("");
   if(t == "1") return("M1");
   if(t == "5") return("M5");
   if(t == "15") return("M15");
   if(t == "30") return("M30");
   if(t == "60") return("H1");
   if(t == "240") return("H4");
   if(t == "1440") return("D1");
   if(t == "10080") return("W1");
   if(t == "43200") return("MN1");
   return(t);
}

string _GetTimeframeString()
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

string _ResolveSignalFonte(string fonteOverride)
{
   string fonte = _Trim(fonteOverride);
   if(StringLen(fonte) == 0)
      fonte = _Trim(InpSignalFonte);
   if(StringLen(fonte) == 0)
      fonte = "quadrante";
   return(fonte);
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

string _BuildSignalKey(string symbol, string direction, string timeframe, datetime signalTs, string levelId, int levelIndex, double levelPrice)
{
   string sym = _ToLower(_NormalizeSymbol(symbol));
   if(StringLen(sym) == 0)
      sym = _ToLower(_NormalizeSymbol(_Symbol));
   string dir = _NormalizeDirection(direction);
   string tf = _ToLower(_NormalizeTf(timeframe));
   if(StringLen(tf) == 0)
      tf = _ToLower(_GetTimeframeString());
   string seed = sym + "|" + dir + "|" + tf + "|" + IntegerToString((int)signalTs) + "|" + levelId + "|" + IntegerToString(levelIndex) + "|" + DoubleToString(levelPrice, _Digits);
   return("sig_" + sym + "_" + dir + "_" + tf + "_" + IntegerToString((int)signalTs) + "_" + _SignalHashSuffix(seed));
}

bool _PostSignalJson(string json, string requestLabel, string &responseText, int &statusCode)
{
   char data[];
   char result[];
   string resultHeaders;

   int len = StringLen(json);
   ArrayResize(data, len);
   for(int i = 0; i < len; i++)
      data[i] = (char)StringGetCharacter(json, i);

   string headers = "Content-Type: application/json\r\n";
   headers += "Accept: application/json\r\n";
   headers += "Authorization: Bearer " + InpBearerToken + "\r\n";
   if(StringLen(_Trim(InpRobotId)) > 0)
      headers += "X-Robot-Id: " + InpRobotId + "\r\n";
   headers += "X-Client: mt5-quadrante\r\n";

   if(InpVerboseSignals)
      Print(requestLabel, " HTTP req: url=", InpApiUrl, " json=", json);

   ResetLastError();
   statusCode = WebRequest("POST", InpApiUrl, headers, 3000, data, result, resultHeaders);
   responseText = CharArrayToString(result);

   if(statusCode == -1)
   {
      int err = GetLastError();
      if(err == 4014 || err == 4060)
         Print("URL nao autorizada. Adicione 'https://gcsoftwares.com' em Ferramentas -> Opcoes -> Experts -> Permitir WebRequest.");
      else
         Print("Falha ao enviar WebRequest. Codigo: ", err);
      return(false);
   }

   if(statusCode >= 200 && statusCode < 300)
   {
      if(InpVerboseSignals)
         Print(requestLabel, " HTTP OK ", statusCode, " resp: ", responseText);
      return(true);
   }

   Print(requestLabel, " HTTP erro=", statusCode, " resp=", responseText);
   return(false);
}

bool _SendCloudExecuteSignal(string symbol, string direction, string timeframe, double levelPrice, string levelId, datetime signalTs, string signalKey, string pattern, datetime touchBarTime)
{
   string sym = _NormalizeSymbol(symbol);
   string dir = _NormalizeDirection(direction);
   string tf = _NormalizeTf(timeframe);
   string fonte = _ResolveSignalFonte("");
   if(StringLen(tf) == 0)
      tf = _GetTimeframeString();
   if(dir == "unknown")
      return(false);

   string json = "{";
   if(StringLen(_Trim(InpRobotId)) > 0)
      json += "\"robot_id\":\"" + InpRobotId + "\",";
   json += "\"symbol\":\"" + sym + "\"";
   json += ",\"direction\":\"" + dir + "\"";
   json += ",\"timeframe\":\"" + tf + "\"";
   json += ",\"timestamp\":" + IntegerToString((int)signalTs);
   json += ",\"action\":\"execute\"";
   json += ",\"fonte\":\"" + fonte + "\"";
   json += ",\"source\":\"metatrader\"";
   json += ",\"event\":\"signal\"";
   json += ",\"signal_key\":\"" + signalKey + "\"";
   if(levelPrice > 0.0)
      json += ",\"level_price\":" + DoubleToString(levelPrice, _Digits);
   if(StringLen(levelId) > 0)
      json += ",\"level_id\":\"" + levelId + "\"";
   if(StringLen(pattern) > 0)
      json += ",\"pattern\":\"" + pattern + "\"";
   if(touchBarTime > 0)
      json += ",\"touch_bar_ts\":" + IntegerToString((int)touchBarTime);
   json += ",\"level_disarmed\":true";
   json += "}";

   string response = "";
   int status = 0;
   bool ok = _PostSignalJson(json, "Sinal", response, status);
   if(ok && InpEnableLog)
      Print("Quadrante: sinal enviado ao painel (", sym, " ", dir, ") fonte=", fonte, " signal_key=", signalKey);
   return(ok);
}

bool _GetClosedBarByTime(ENUM_TIMEFRAMES timeframe, datetime barTime, double &openValue, double &closeValue, double &highValue, double &lowValue)
{
   int shift = iBarShift(_Symbol, timeframe, barTime, false);
   if(shift <= 0)
      return(false);
   if(iTime(_Symbol, timeframe, shift) != barTime)
      return(false);

   openValue = iOpen(_Symbol, timeframe, shift);
   closeValue = iClose(_Symbol, timeframe, shift);
   highValue = iHigh(_Symbol, timeframe, shift);
   lowValue = iLow(_Symbol, timeframe, shift);
   return(true);
}

int _EvaluateBinaryOutcome(int direction, double openValue, double closeValue)
{
   if(closeValue > openValue)
      return(direction > 0 ? QD_OUTCOME_WIN : QD_OUTCOME_LOSS);
   if(closeValue < openValue)
      return(direction < 0 ? QD_OUTCOME_WIN : QD_OUTCOME_LOSS);
   return(QD_OUTCOME_DRAW);
}

bool _BuildCycleFromGuideShift(int guideShift, QuadranteCycle &cycle)
{
   ZeroMemory(cycle);

   datetime guideTime = iTime(_Symbol, PERIOD_M5, guideShift);
   if(guideTime <= 0)
      return(false);

   double guideOpen = iOpen(_Symbol, PERIOD_M5, guideShift);
   double guideClose = iClose(_Symbol, PERIOD_M5, guideShift);
   if(guideOpen <= 0.0 && guideClose <= 0.0)
      return(false);

   cycle.guideTime = guideTime;
   cycle.cycleStartTime = guideTime + 60;
   cycle.guideDoji = (MathAbs(guideClose - guideOpen) <= (_Point * 0.1));
   cycle.guideBull = (guideClose > guideOpen);
   cycle.entryDirection = (cycle.guideBull ? 1 : -1);
   cycle.entry1Time = cycle.cycleStartTime + (_GuideEntryMinuteClamped() - 1) * 60;
   cycle.entry2Time = (InpEnableRetryOnLoss ? cycle.entry1Time + 60 : 0);
   cycle.entry1Result = QD_OUTCOME_PENDING;
   cycle.entry2Result = QD_OUTCOME_PENDING;
   cycle.finalResult = QD_OUTCOME_PENDING;
   cycle.attemptsUsed = 0;
   cycle.complete = false;
   cycle.trendAllowed = true;
   cycle.trendAlignedBars = 0;
   cycle.marketRegime = QD_REGIME_LATERAL;
   cycle.trendSlopePoints = 0.0;

   if(cycle.guideDoji)
   {
      cycle.complete = true;
      return(true);
   }

   cycle.trendAllowed = _TrendFilterPasses(
      cycle.entry1Time,
      cycle.entryDirection,
      cycle.marketRegime,
      cycle.trendAlignedBars,
      cycle.trendSlopePoints
   );
   if(g_trendFilterEnabled && !cycle.trendAllowed)
   {
      cycle.complete = true;
      return(true);
   }

   double o1 = 0.0, c1 = 0.0, h1 = 0.0, l1 = 0.0;
   if(!_GetClosedBarByTime(PERIOD_M1, cycle.entry1Time, o1, c1, h1, l1))
      return(true);

   cycle.entry1Closed = true;
   cycle.entry1Result = _EvaluateBinaryOutcome(cycle.entryDirection, o1, c1);
   cycle.attemptsUsed = 1;

   if(cycle.entry1Result == QD_OUTCOME_WIN || cycle.entry1Result == QD_OUTCOME_DRAW || cycle.entry2Time <= 0)
   {
      cycle.finalResult = cycle.entry1Result;
      cycle.complete = true;
      return(true);
   }

   double o2 = 0.0, c2 = 0.0, h2 = 0.0, l2 = 0.0;
   if(!_GetClosedBarByTime(PERIOD_M1, cycle.entry2Time, o2, c2, h2, l2))
      return(true);

   cycle.entry2Closed = true;
   cycle.entry2Result = _EvaluateBinaryOutcome(cycle.entryDirection, o2, c2);
   cycle.finalResult = cycle.entry2Result;
   cycle.attemptsUsed = 2;
   cycle.complete = true;
   return(true);
}

int _CollectCycles(QuadranteCycle &cycles[], int maxCycles, bool onlyCompleted)
{
   ArrayResize(cycles, 0);

   int totalM5 = Bars(_Symbol, PERIOD_M5);
   if(totalM5 <= 2)
      return(0);

   int collected = 0;
   for(int shift = 1; shift < totalM5 - 1 && collected < maxCycles; shift++)
   {
      QuadranteCycle cycle;
      if(!_BuildCycleFromGuideShift(shift, cycle))
         continue;
      if(g_trendFilterEnabled && !cycle.trendAllowed)
         continue;
      if(onlyCompleted && !cycle.complete)
         continue;
      ArrayResize(cycles, collected + 1);
      cycles[collected] = cycle;
      collected++;
   }
   return(collected);
}

void _CreateVLine(string name, datetime when, color lineColor, int width, ENUM_LINE_STYLE style)
{
   if(when <= 0)
      return;
   if(ObjectFind(0, name) < 0)
      ObjectCreate(0, name, OBJ_VLINE, 0, when, 0);
   ObjectSetInteger(0, name, OBJPROP_TIME, when);
   ObjectSetInteger(0, name, OBJPROP_COLOR, lineColor);
   ObjectSetInteger(0, name, OBJPROP_WIDTH, width);
   ObjectSetInteger(0, name, OBJPROP_STYLE, style);
   ObjectSetInteger(0, name, OBJPROP_BACK, true);
   ObjectSetInteger(0, name, OBJPROP_HIDDEN, false);
   ObjectSetInteger(0, name, OBJPROP_SELECTABLE, false);
}

void _CreateTextAtTime(string name, datetime when, double price, string text, color txtColor, int fontSize)
{
   if(when <= 0 || price <= 0.0)
      return;
   if(ObjectFind(0, name) < 0)
      ObjectCreate(0, name, OBJ_TEXT, 0, when, price);
   ObjectMove(0, name, 0, when, price);
   ObjectSetString(0, name, OBJPROP_TEXT, text);
   ObjectSetInteger(0, name, OBJPROP_COLOR, txtColor);
   ObjectSetInteger(0, name, OBJPROP_FONTSIZE, fontSize);
   ObjectSetInteger(0, name, OBJPROP_ANCHOR, ANCHOR_LEFT_LOWER);
   ObjectSetInteger(0, name, OBJPROP_HIDDEN, false);
   ObjectSetInteger(0, name, OBJPROP_SELECTABLE, false);
}

void _CreateArrowAtBar(string name, datetime barTime, int direction, string tag)
{
   if(!InpDrawSignalArrows || barTime <= 0)
      return;

   int shift = iBarShift(_Symbol, PERIOD_M1, barTime, false);
   if(shift < 0 || iTime(_Symbol, PERIOD_M1, shift) != barTime)
      return;

   double highValue = iHigh(_Symbol, PERIOD_M1, shift);
   double lowValue = iLow(_Symbol, PERIOD_M1, shift);
   double price = (direction > 0 ? lowValue - InpArrowOffsetPoints * _Point : highValue + InpArrowOffsetPoints * _Point);

   if(ObjectFind(0, name) < 0)
      ObjectCreate(0, name, OBJ_ARROW, 0, barTime, price);
   ObjectMove(0, name, 0, barTime, price);
   ObjectSetInteger(0, name, OBJPROP_ARROWCODE, (direction > 0 ? InpArrowCodeBuy : InpArrowCodeSell));
   ObjectSetInteger(0, name, OBJPROP_COLOR, (direction > 0 ? InpGuideBullColor : InpGuideBearColor));
   ObjectSetInteger(0, name, OBJPROP_WIDTH, 1);
   ObjectSetInteger(0, name, OBJPROP_HIDDEN, false);
   ObjectSetInteger(0, name, OBJPROP_SELECTABLE, false);

   string textName = name + "_TXT";
   _CreateTextAtTime(textName,
                     barTime,
                     (direction > 0 ? price - (6 * _Point) : price + (6 * _Point)),
                     tag,
                     (direction > 0 ? InpGuideBullColor : InpGuideBearColor),
                     8);
}

void _DrawCycle(const QuadranteCycle &cycle, int index)
{
   string base = _ObjName("CYCLE_" + IntegerToString(index) + "_" + IntegerToString((int)cycle.guideTime));

   _CreateVLine(base + "_GUIDE_VL", cycle.guideTime, InpGuideLineColor, 2, STYLE_SOLID);

   if(InpDrawGuideLabels)
   {
      int shiftGuide = iBarShift(_Symbol, PERIOD_M1, cycle.guideTime, false);
      if(shiftGuide >= 0)
      {
         double highGuide = iHigh(_Symbol, PERIOD_M1, shiftGuide);
         double lowGuide = iLow(_Symbol, PERIOD_M1, shiftGuide);
         double labelPrice = highGuide + MathMax(12, InpArrowOffsetPoints) * _Point;
         color guideColor = (cycle.guideDoji ? clrSilver : (cycle.guideBull ? InpGuideBullColor : InpGuideBearColor));
         _CreateTextAtTime(base + "_GUIDE_TXT", cycle.guideTime, labelPrice, _GuideLabel(cycle.guideBull, cycle.guideDoji), guideColor, 8);
         if(cycle.entry1Time > 0)
         {
            double infoPrice = lowGuide - MathMax(22, InpArrowOffsetPoints + 10) * _Point;
            string plan = _EntryCandleLabel() + ": " + _DirectionLabel(cycle.entryDirection);
            if(cycle.entry2Time > 0)
               plan += " | gale: " + _DirectionLabel(cycle.entryDirection);
            _CreateTextAtTime(base + "_PLAN_TXT", cycle.entry1Time, infoPrice, plan, clrDeepSkyBlue, 8);
         }
      }
   }

   if(cycle.entry1Closed)
      _CreateArrowAtBar(base + "_ENTRY1", cycle.entry1Time, cycle.entryDirection, "E1 " + _OutcomeLabel(cycle.entry1Result));
   if(cycle.entry2Closed)
      _CreateArrowAtBar(base + "_ENTRY2", cycle.entry2Time, cycle.entryDirection, "G1 " + _OutcomeLabel(cycle.entry2Result));
}

void _ComputeStats(const QuadranteCycle &cycles[], int available, int window, int &wins, int &losses, int &draws, int &counted)
{
   wins = 0;
   losses = 0;
   draws = 0;
   counted = 0;

   for(int i = 0; i < available && counted < window; i++)
   {
      if(!cycles[i].complete || cycles[i].guideDoji)
         continue;

      counted++;
      if(cycles[i].finalResult == QD_OUTCOME_WIN)
         wins++;
      else if(cycles[i].finalResult == QD_OUTCOME_LOSS)
         losses++;
      else
         draws++;
   }
}

string _StatsLine(const QuadranteCycle &cycles[], int available, int window)
{
   int wins = 0, losses = 0, draws = 0, counted = 0;
   _ComputeStats(cycles, available, window, wins, losses, draws, counted);
   double hit = (counted > 0 ? (100.0 * wins / counted) : 0.0);
   return("Ultimas " + IntegerToString(window) + ": W" + IntegerToString(wins) +
          " L" + IntegerToString(losses) +
          " D" + IntegerToString(draws) +
          " | Hit " + DoubleToString(hit, 1) + "%");
}

string _CurrentCycleLine()
{
   QuadranteCycle cycle;
   if(!_BuildCycleFromGuideShift(0, cycle))
      return("Sem ciclo ativo");
   if(cycle.guideDoji)
      return("Guia atual: DOJI");

   string line = _GuideLabel(cycle.guideBull, cycle.guideDoji) +
                 " -> " + _EntryCandleLabel() + ": " + _DirectionLabel(cycle.entryDirection);
   if(g_trendFilterEnabled)
   {
      line += " | " + _MarketRegimeLabel(cycle.marketRegime);
      line += (cycle.trendAllowed ? " OK" : " BLOQUEADA");
   }
   if(InpEnableRetryOnLoss && cycle.entry2Time > 0)
      line += " | gale na vela seguinte";
   return(line);
}

string _TrendFilterUiText()
{
   return("Filtro regime: " + string(g_trendFilterEnabled ? "ON" : "OFF") +
          " | EMA " + IntegerToString(MathMax(2, InpTrendMAPeriod)) +
          " | lookback " + IntegerToString(MathMax(5, InpTrendLookbackBars)) +
          " | alinhados " + IntegerToString(MathMax(1, MathMin(MathMax(5, InpTrendLookbackBars), InpTrendMinAlignedBars))) +
          " | slope " + DoubleToString(InpTrendSlopeMinPoints, 1) + " pts");
}

void _RefreshUi(const QuadranteCycle &cycles[], int available)
{
   if(!InpEnableChartUi)
   {
      _DeleteObjectsByPrefix(_UiName(""));
      return;
   }

   int x = InpUiX;
   int y = InpUiY;
   _CreateRectLabel(_UiName("BOX"), x, y, 350, 142, clrBlack);
   _CreateLabel(_UiName("TITLE"), "Quadrante M5 -> M1", x + 8, y + 6, clrWhite, 10);

   color statusColor = (_IsM1Chart() ? clrLimeGreen : clrOrange);
   string status = (_IsM1Chart() ? "Grafico M1 OK" : "Use no grafico M1");
   _CreateLabel(_UiName("STATUS"), status, x + 8, y + 24, statusColor, 9);
   _CreateLabel(_UiName("CURRENT"), _CurrentCycleLine(), x + 8, y + 42, clrSilver, 8);
   _CreateLabel(_UiName("STAT20"), _StatsLine(cycles, available, MathMax(1, InpStatsWindowLong)), x + 8, y + 60, clrDeepSkyBlue, 9);
   _CreateButton(_UiName("PANEL_TOGGLE"),
                 (g_panelSignalEnabled ? "Envio painel: ON" : "Envio painel: OFF"),
                 x + 8,
                 y + 78,
                 150,
                 20,
                 (g_panelSignalEnabled ? clrDarkGreen : C'55,55,55'),
                 clrWhite);
   _CreateButton(_UiName("TREND_TOGGLE"),
                 (g_trendFilterEnabled ? "Filtro regime: ON" : "Filtro regime: OFF"),
                 x + 166,
                 y + 78,
                 150,
                 20,
                 (g_trendFilterEnabled ? clrDarkGreen : C'55,55,55'),
                 clrWhite);
   _CreateLabel(_UiName("FILTER_INFO"),
                _TrendFilterUiText(),
                x + 8,
                 y + 102,
                (g_trendFilterEnabled ? clrSilver : clrOrange),
                8);

   if(available > 0)
   {
      string lastLine = "Ultimo fechado: " + TimeToString(cycles[0].guideTime, TIME_DATE | TIME_MINUTES);
      if(cycles[0].guideDoji)
         lastLine += " | DOJI";
      else
      {
         lastLine += " | " + _OutcomeLabel(cycles[0].finalResult) + " em " + IntegerToString(cycles[0].attemptsUsed) + " tentativa(s)";
         if(g_trendFilterEnabled)
            lastLine += " | " + _MarketRegimeLabel(cycles[0].marketRegime);
      }
      _CreateLabel(_UiName("LAST"), lastLine, x + 8, y + 120, clrWhite, 8);
   }
   else
   {
      _CreateLabel(_UiName("LAST"), "Sem ciclos suficientes ainda", x + 8, y + 120, clrWhite, 8);
   }
}

void _RebuildVisuals()
{
   _DeleteObjectsByPrefix(_ObjName(""));

   QuadranteCycle cycles[];
   int available = _CollectCycles(cycles, MathMax(5, MathMax(InpGuideCyclesToDraw, InpStatsWindowLong + 5)), false);

   int drawn = 0;
   for(int i = 0; i < available && drawn < InpGuideCyclesToDraw; i++)
   {
      _DrawCycle(cycles[i], drawn);
      drawn++;
   }

   // Draw the current M5 guide immediately at birth, without affecting closed-cycle stats.
   QuadranteCycle liveCycle;
   if(drawn < InpGuideCyclesToDraw && _BuildCycleFromGuideShift(0, liveCycle))
   {
      bool duplicated = (available > 0 && cycles[0].guideTime == liveCycle.guideTime);
      if(!duplicated)
         _DrawCycle(liveCycle, drawn);
   }

   _RefreshUi(cycles, available);
   ChartRedraw(0);
}

void _EmitLiveSignalIfNeeded()
{
   if(!_IsM1Chart())
      return;

   datetime currentBarTime = iTime(_Symbol, PERIOD_M1, 0);
   if(currentBarTime <= 0)
      return;

   QuadranteCycle cycle;
   if(!_BuildCycleFromGuideShift(0, cycle))
      return;
   if(cycle.guideDoji)
      return;
   if(g_trendFilterEnabled && !cycle.trendAllowed)
      return;

   string key = "";
   string message = "";
   string direction = "";
   string levelId = "";
   string pattern = "";

   if(currentBarTime == cycle.entry1Time)
   {
      key = IntegerToString((int)cycle.guideTime) + "_E1";
      message = "Quadrante " + _NormalizeSymbol(_Symbol) + " " + _DirectionLabel(cycle.entryDirection) + " na " + _EntryCandleLabel() + " M1";
      direction = (cycle.entryDirection > 0 ? "call" : "put");
      levelId = "quadrante_entry";
      pattern = "quadrante";
   }

   if(key == "" || key == g_lastAlertKey || currentBarTime == g_lastAlertBarTime)
      return;

   g_lastAlertKey = key;
   g_lastAlertBarTime = currentBarTime;

   if(InpEnableLog)
      Print(
         message,
         " | guia=", _GuideLabel(cycle.guideBull, cycle.guideDoji),
         " | regime=", _MarketRegimeLabel(cycle.marketRegime),
         " | inicio ciclo=", TimeToString(cycle.cycleStartTime, TIME_MINUTES)
      );

   if(InpEnableSignalAlert)
      Alert(message);
   if(InpEnableSignalSound)
      PlaySound(InpSignalSoundFile);

   if(g_panelSignalEnabled)
   {
      double levelPrice = iOpen(_Symbol, PERIOD_M1, 0);
      datetime signalTs = TimeCurrent();
      string signalKey = _BuildSignalKey(_Symbol, direction, "M1", signalTs, levelId, -1, levelPrice);
      bool sent = _SendCloudExecuteSignal(_Symbol, direction, "M1", levelPrice, levelId, signalTs, signalKey, pattern, cycle.guideTime);
      if(!sent && InpEnableLog)
         Print("Quadrante: falha ao enviar sinal ao painel. fonte=", _ResolveSignalFonte(""));
   }
}

int OnInit()
{
   g_panelSignalEnabled = InpEnablePanelSignal;
   g_trendFilterEnabled = InpEnableTrendFilter;
   _EnsureTrendMaHandle();
   if(InpEnableLog)
      Print("EA Quadrante MT5 iniciado. simbolo=", _NormalizeSymbol(_Symbol), " tf=", EnumToString(_Period), " fonte=", _ResolveSignalFonte(""));

   _RebuildVisuals();
   g_lastSeenM1BarTime = iTime(_Symbol, PERIOD_M1, 0);
   return(INIT_SUCCEEDED);
}

void OnChartEvent(const int id, const long &lparam, const double &dparam, const string &sparam)
{
   if(!InpEnableChartUi)
      return;
   if(id != CHARTEVENT_OBJECT_CLICK)
      return;

   if(sparam == _UiName("PANEL_TOGGLE"))
   {
      g_panelSignalEnabled = !g_panelSignalEnabled;
      if(InpEnableLog)
         Print("Quadrante: envio ao painel = ", (g_panelSignalEnabled ? "ON" : "OFF"));
      _RebuildVisuals();
      return;
   }

   if(sparam == _UiName("TREND_TOGGLE"))
   {
      g_trendFilterEnabled = !g_trendFilterEnabled;
      if(InpEnableLog)
         Print("Quadrante: filtro de regime = ", (g_trendFilterEnabled ? "ON" : "OFF"));
      _RebuildVisuals();
   }
}

void OnDeinit(const int reason)
{
   if(g_trendMaHandle != INVALID_HANDLE)
   {
      IndicatorRelease(g_trendMaHandle);
      g_trendMaHandle = INVALID_HANDLE;
   }
   _DeleteObjectsByPrefix(_ObjName(""));
   _DeleteObjectsByPrefix(_UiName(""));
}

void OnTick()
{
   datetime currentM1BarTime = iTime(_Symbol, PERIOD_M1, 0);
   if(currentM1BarTime != g_lastSeenM1BarTime)
   {
      g_lastSeenM1BarTime = currentM1BarTime;
      _RebuildVisuals();
   }

   _EmitLiveSignalIfNeeded();
}
