#property copyright "Copyright 2026, GC Softwares"
#property link      "https://gcsoftwares.com"
#property version   "1.00"
#property strict

enum ENUM_BB_SIGNAL_MODE
{
   BB_SIGNAL_TOUCH_RSI = 0,
   BB_SIGNAL_TOUCH_PATTERN = 1,
   BB_SIGNAL_TOUCH_RSI_PATTERN = 2
};

enum ENUM_BB_FILTER_PRESET
{
   BB_FILTER_PRESET_M15 = 0,
   BB_FILTER_PRESET_M5 = 1
};

#define BB_EVENT_FORCE_SCORE_REFRESH 1
#define BB_EVENT_FORCE_CONFIG_REFRESH 2
#define BB_PATTERN_SCORE_COUNT 13
#define BB_SKIP_WAIT_LOSS 0
#define BB_SKIP_SEND_NEXT 1

input string InpApiUrl = "https://gcsoftwares.com/api/signals";
input string InpBearerToken = "wcClv0vHJmGSXTuDBJOAJXMj7EKg0lDP9kVwKzu9KUAGp4o3IyjBGhXjWgGG66oC";
input string InpRobotId = "demo";
input string InpSignalFonte = "h4_wick_sma100";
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
input int    InpUiButtonW = 150;
input int    InpUiButtonH = 22;
input bool   InpEnableScorePanel = true;

input ENUM_TIMEFRAMES InpReferenceTimeframe = PERIOD_H4;
input int    InpSmaPeriod = 100;
input int    InpSmaMethod = MODE_SMA;
input int    InpSmaAppliedPrice = PRICE_CLOSE;
input bool   InpDrawSmaLine = true;
input int    InpDrawSmaBars = 800;
input color  InpSmaColor = clrDodgerBlue;
input int    InpSmaLineWidth = 1;
input bool   InpDrawH4WickLevels = true;
input int    InpDrawH4LevelCount = 80;
input color  InpH4WickColor = clrMagenta;
input int    InpH4WickLineWidth = 2;
input int    InpH4BreakTolerancePoints = 0;
input int    InpSmaTouchTolerancePoints = 5;
input int    InpBreakTouchMemoryBars = 24;

input int    InpBollingerPeriod = 20;
input double InpBollingerDeviation = 2.5;
input int    InpBollingerShift = 0;
input ENUM_APPLIED_PRICE InpBollingerAppliedPrice = PRICE_CLOSE;
input bool   InpDrawBollingerBands = true;
input int    InpDrawBandsBars = 800;
input color  InpUpperBandColor = clrTomato;
input color  InpMiddleBandColor = clrSilver;
input color  InpLowerBandColor = clrDeepSkyBlue;
input int    InpBandLineWidth = 1;
input bool   InpDrawSignalArrows = true;
input color  InpCallArrowColor = clrLime;
input color  InpPutArrowColor = clrRed;
input int    InpArrowCodeCall = 233;
input int    InpArrowCodePut = 234;
input int    InpArrowOffsetPoints = 12;
input bool   InpDrawPatternLabels = true;
input int    InpPatternLabelOffsetPoints = 22;
input bool   InpDrawTouchMarkers = true;
input color  InpTouchLowerColor = clrAqua;
input color  InpTouchUpperColor = clrOrangeRed;
input int    InpTouchMarkerCodeLower = 159;
input int    InpTouchMarkerCodeUpper = 159;
input int    InpTouchMarkerOffsetPoints = 6;
input int    InpBandNearTolerancePoints = 2;             // Aceita toque visual ate essa distancia da banda
input int    InpBandMinPenetrationPoints = 1;            // 0=basta tocar; >0=precisa romper a banda
input bool   InpRequireCloseInsideBand = true;
input int    InpTouchMemoryBars = 3;
input bool   InpBackfillVisualsOnInit = true;
input int    InpBackfillVisualBars = 800;
input ENUM_BB_SIGNAL_MODE InpSignalMode = BB_SIGNAL_TOUCH_RSI_PATTERN;

input bool   InpEnableBullishEngulfing = true;
input bool   InpEnableBearishEngulfing = true;
input bool   InpEnableHammer = true;
input bool   InpEnableShootingStar = true;
input bool   InpEnableDoji = true;
input bool   InpEnablePiercingLine = true;
input bool   InpEnableDarkCloudCover = true;
input bool   InpEnableMorningStar = true;
input bool   InpEnableEveningStar = true;
input bool   InpUseRsiFilter = true;
input int    InpRsiPeriod = 14;
input double InpRsiOversold = 20.0;
input double InpRsiOverbought = 80.0;
input bool   InpUseEmaTrendFilter = true;
input bool   InpEnableH4Confluence = true;
input bool   InpEnableH4TouchOnlyMode = false;
input int    InpTrendFastEmaPeriod = 21;
input int    InpTrendSlowEmaPeriod = 50;
input int    InpTrendSlopeLookback = 30;
input double InpTrendMinSeparationPoints = 8.0;
input double InpMinBodyPoints = 8.0;
input double InpDojiMaxBodyPoints = 3.0;
input double InpHammerShadowBodyRatio = 2.0;
input double InpOppositeShadowMaxBodyRatio = 0.7;

input int    InpResultTolerancePoints = 0;
input int    InpPreCloseLeadSeconds = 5;
input bool   InpEnableNextCandleColorConfirm = false;
input bool   InpEnableScalperMode = false;
input double InpScalperLots = 0.01;
input int    InpScalperTakeProfitPoints = 800;
input int    InpScalperStopLossPoints = 400;
input bool   InpEnableSkipUntilLossCycle = false;
input bool   InpEnableLossStreakBlock = true;
input int    InpLossStreakThreshold = 2;
input int    InpBlockNextSignalsCount = 3;

datetime g_lastClosedBarTime = 0;
datetime g_lastTriggeredSignalBarTime = 0;
bool     g_lowerTouchActive = false;
bool     g_upperTouchActive = false;
int      g_lowerTouchBarsLeft = 0;
int      g_upperTouchBarsLeft = 0;
double   g_lowerTouchBandPrice = 0.0;
double   g_upperTouchBandPrice = 0.0;
datetime g_lowerTouchBarTime = 0;
datetime g_upperTouchBarTime = 0;

bool     g_pendingActive = false;
bool     g_pendingIsCall = false;
double   g_pendingEntryPrice = 0.0;
datetime g_pendingEntryBarTime = 0;
datetime g_pendingSignalTs = 0;
string   g_pendingSignalKey = "";
string   g_pendingSignalTf = "";
string   g_pendingFonte = "";
string   g_pendingPattern = "";
bool     g_pendingUseEntryBarOpen = false;
int      g_consecutiveLosses = 0;
int      g_blockRemainingSignals = 0;
ENUM_BB_SIGNAL_MODE g_signalModeCurrent = BB_SIGNAL_TOUCH_RSI;
bool     g_enableBullishEngulfing = true;
bool     g_enableBearishEngulfing = true;
bool     g_enableHammer = true;
bool     g_enableShootingStar = true;
bool     g_enableDoji = true;
bool     g_enablePiercingLine = true;
bool     g_enableDarkCloudCover = true;
bool     g_enableMorningStar = true;
bool     g_enableEveningStar = true;
bool     g_useEmaTrendFilter = false;
bool     g_h4ConfluenceEnabled = true;
bool     g_h4TouchOnlyModeEnabled = false;
ENUM_TIMEFRAMES g_referenceTimeframeCurrent = PERIOD_H4;
int      g_scoreWins = 0;
int      g_scoreLosses = 0;
int      g_scoreDraws = 0;
int      g_scoreSignals = 0;
int      g_trendSlopeLookbackCurrent = 30;
ENUM_BB_FILTER_PRESET g_filterPresetCurrent = BB_FILTER_PRESET_M15;
double   g_rsiOversoldCurrent = 20.0;
double   g_rsiOverboughtCurrent = 80.0;
int      g_bandNearToleranceCurrent = 2;
int      g_bandMinPenetrationCurrent = 1;
bool     g_skipUntilLossEnabled = false;
bool     g_skipPendingActive = false;
bool     g_skipPendingSent = false;
bool     g_skipPendingIsCall = false;
double   g_skipPendingEntryPrice = 0.0;
datetime g_skipPendingEntryBarTime = 0;
datetime g_skipPendingSignalTs = 0;
string   g_skipPendingSignalKey = "";
string   g_skipPendingSignalTf = "";
string   g_skipPendingFonte = "";
string   g_skipPendingPattern = "";
string   g_skipLastResult = "";
string   g_skipLastSymbol = "";
bool     g_skipLastSent = false;
bool     g_preCloseEnabled = false;
bool     g_nextCandleColorConfirmEnabled = false;
bool     g_panelSignalEnabled = false;
bool     g_nextCandleColorPendingActive = false;
bool     g_nextCandleColorPendingIsCall = false;
double   g_nextCandleColorPendingBandPrice = 0.0;
datetime g_nextCandleColorPendingTouchBarTime = 0;
string   g_nextCandleColorPendingPattern = "";
datetime g_nextCandleColorPendingPatternBarTime = 0;
double   g_nextCandleColorPendingPatternAnchorPrice = 0.0;
datetime g_referenceH4BarTime = 0;
double   g_referenceH4High = 0.0;
double   g_referenceH4Low = 0.0;
bool     g_h4UpperBreakActive = false;
bool     g_h4LowerBreakActive = false;
int      g_h4UpperBreakBarsLeft = 0;
int      g_h4LowerBreakBarsLeft = 0;
datetime g_h4UpperBreakBarTime = 0;
datetime g_h4LowerBreakBarTime = 0;
int      g_patternWins[BB_PATTERN_SCORE_COUNT];
int      g_patternLosses[BB_PATTERN_SCORE_COUNT];
int      g_patternDraws[BB_PATTERN_SCORE_COUNT];
int      g_patternSignals[BB_PATTERN_SCORE_COUNT];

int OnInit()
{
   g_signalModeCurrent = InpSignalMode;
   _LoadPatternTogglesFromInputs();
   g_useEmaTrendFilter = InpUseEmaTrendFilter;
   g_h4ConfluenceEnabled = InpEnableH4Confluence;
   g_h4TouchOnlyModeEnabled = InpEnableH4TouchOnlyMode;
   g_referenceTimeframeCurrent = (InpReferenceTimeframe == PERIOD_H1 ? PERIOD_H1 : PERIOD_H4);
   g_trendSlopeLookbackCurrent = MathMax(1, InpTrendSlopeLookback);
   g_skipUntilLossEnabled = InpEnableSkipUntilLossCycle;
   g_preCloseEnabled = false;
   g_nextCandleColorConfirmEnabled = InpEnableNextCandleColorConfirm;
   g_panelSignalEnabled = InpEnablePanelSignal;
   _ApplyFilterPreset(BB_FILTER_PRESET_M15);
   _LoadSharedSignalMode();
   _LoadSharedH4ConfluenceEnabled();
   _LoadSharedTrendLookback();
   _LoadSharedFilterPreset();
   _LoadSharedPatternToggles();
   _LoadSharedSkipUntilLossEnabled();
   _LoadSharedPreCloseEnabled();
   _LoadSharedNextCandleColorConfirmEnabled();
   _LoadSharedPanelSignalEnabled();
   _LoadSharedH4TouchOnlyModeEnabled();
   _LoadSharedReferenceTimeframe();
   if(InpEnableLog)
      Print("EA Bollinger Candles Bridge iniciado. fonte=", _ResolveSignalFonte(""), " tf=", _GetTimeframeString());
   _DeleteObjectsByPrefix("BB_SIG_");
   _DeleteObjectsByPrefix("BB_PAT_");
   _DeleteObjectsByPrefix("BB_TOUCH_");
   if(Bars > 2)
      g_lastClosedBarTime = Time[1];
   _UpdateBollingerVisuals();
   _CreateChartUi();
   if(InpBackfillVisualsOnInit)
      _BackfillHistoricalVisuals();
   _SyncGlobalScoreboard();
   return(INIT_SUCCEEDED);
}

void OnDeinit(const int reason)
{
   _DeleteBollingerVisuals();
   _DeleteObjectsByPrefix("BB_SIG_");
   _DeleteObjectsByPrefix("BB_PAT_");
   _DeleteObjectsByPrefix("BB_TOUCH_");
   _DeleteChartUi();
   _DeleteGlobalScoreboard();
}

void OnTick()
{
   if(Bars < MathMax(10, InpBollingerPeriod + 5)) return;
   _LoadSharedSignalMode();
   _LoadSharedH4ConfluenceEnabled();
   _LoadSharedPatternToggles();
   _LoadSharedSkipUntilLossEnabled();
   _LoadSharedPreCloseEnabled();
   _LoadSharedNextCandleColorConfirmEnabled();
   _LoadSharedPanelSignalEnabled();
   _LoadSharedH4TouchOnlyModeEnabled();
   _LoadSharedReferenceTimeframe();
   _UpdateBollingerVisuals();
   _SyncGlobalScoreboard();
   _RefreshChartUi();
   _ProcessPendingVirtualResult();
   _ProcessSkipCyclePending();
   _TryPreCloseSignal();

   datetime closedBarTime = iTime(_Symbol, _Period, 1);
   if(closedBarTime <= 0 || closedBarTime == g_lastClosedBarTime) return;
   g_lastClosedBarTime = closedBarTime;
   _OnNewClosedBar();
}

void OnChartEvent(const int id, const long &lparam, const double &dparam, const string &sparam)
{
   if(id == CHARTEVENT_CUSTOM + BB_EVENT_FORCE_SCORE_REFRESH && sparam == "BB_FORCE_SCORE_REFRESH")
   {
      _SyncGlobalScoreboard();
      _RefreshChartUi();
      return;
   }

   if(id == CHARTEVENT_CUSTOM + BB_EVENT_FORCE_CONFIG_REFRESH && sparam == "BB_FORCE_CONFIG_REFRESH")
   {
      bool changed = _LoadSharedSignalMode();
      if(_LoadSharedH4ConfluenceEnabled()) changed = true;
      if(_LoadSharedTrendLookback()) changed = true;
      if(_LoadSharedFilterPreset()) changed = true;
      if(_LoadSharedPatternToggles()) changed = true;
      if(_LoadSharedSkipUntilLossEnabled()) changed = true;
      if(_LoadSharedPreCloseEnabled()) changed = true;
      if(_LoadSharedNextCandleColorConfirmEnabled()) changed = true;
      if(_LoadSharedPanelSignalEnabled()) changed = true;
      if(_LoadSharedH4TouchOnlyModeEnabled()) changed = true;
      if(_LoadSharedReferenceTimeframe()) changed = true;
      _SyncGlobalScoreboard();
      if(changed)
         _RebuildSignalVisuals();
      else
         _RefreshChartUi();
      return;
   }

   if(!InpEnableChartUi) return;
   if(id != CHARTEVENT_OBJECT_CLICK) return;
   if(StringFind(sparam, "BB_UI_") == 0)
      _BroadcastScoreboardRefresh();

   if(sparam == "BB_UI_TREND_TOGGLE")
   {
      _ToggleH4Confluence();
      return;
   }

   if(sparam == "BB_UI_SKIP_CYCLE_TOGGLE")
   {
      _ToggleSkipUntilLossCycle();
      return;
   }

   if(sparam == "BB_UI_PRECLOSE_TOGGLE")
   {
      _TogglePreClose();
      return;
   }

   if(sparam == "BB_UI_NEXT_CANDLE_COLOR_TOGGLE")
   {
      _ToggleNextCandleColorConfirm();
      return;
   }

   if(sparam == "BB_UI_PANEL_SIGNAL_TOGGLE")
   {
      _TogglePanelSignal();
      return;
   }

   if(sparam == "BB_UI_H4_TOUCH_ONLY_TOGGLE")
   {
      _ToggleH4TouchOnlyMode();
      return;
   }

   if(sparam == "BB_UI_REFERENCE_TF_TOGGLE")
   {
      _ToggleReferenceTimeframe();
      return;
   }
}


int _VisualHistoryBars()
{
   return(MathMax(10, MathMax(MathMax(InpDrawSmaBars, InpBackfillVisualBars), InpDrawBandsBars)));
}

void _UpsertVisualSegment(string prefix, int index, datetime t1, double p1, datetime t2, double p2, color lineColor, int lineWidth)
{
   if(t1 <= 0 || t2 <= 0 || p1 <= 0.0 || p2 <= 0.0) return;
   string name = prefix + IntegerToString(index);
   if(ObjectFind(0, name) < 0)
      ObjectCreate(0, name, OBJ_TREND, 0, t1, p1, t2, p2);
   else
   {
      ObjectMove(0, name, 0, t1, p1);
      ObjectMove(0, name, 1, t2, p2);
   }
   ObjectSetInteger(0, name, OBJPROP_RAY, false);
   ObjectSetInteger(0, name, OBJPROP_COLOR, lineColor);
   ObjectSetInteger(0, name, OBJPROP_WIDTH, lineWidth);
   ObjectSetInteger(0, name, OBJPROP_STYLE, STYLE_SOLID);
   ObjectSetInteger(0, name, OBJPROP_BACK, false);
   ObjectSetInteger(0, name, OBJPROP_HIDDEN, true);
   ObjectSetInteger(0, name, OBJPROP_SELECTABLE, false);
   ObjectSetInteger(0, name, OBJPROP_SELECTED, false);
}

void _DeleteUnusedVisualSegments(string prefix, int usedMaxIndex, int fallbackRange)
{
   int start = MathMax(1, usedMaxIndex + 1);
   int stop = MathMax(start + 50, fallbackRange + 50);
   for(int i = start; i <= stop; i++)
   {
      string name = prefix + IntegerToString(i);
      if(ObjectFind(0, name) >= 0)
         ObjectDelete(0, name);
   }
}

bool _LoadReferenceH4Levels(datetime barTime, datetime &refH4BarTime, double &refHigh, double &refLow)
{
   refH4BarTime = 0;
   refHigh = 0.0;
   refLow = 0.0;
   int refTfSeconds = PeriodSeconds(g_referenceTimeframeCurrent);
   int chartTfSeconds = _CurrentTfSeconds();
   if(refTfSeconds <= 0 || chartTfSeconds <= 0) return(false);
   datetime closeTime = barTime + chartTfSeconds;
   datetime refOpenTime = ((closeTime / refTfSeconds) * refTfSeconds) - refTfSeconds;
   if(refOpenTime <= 0) return(false);
   int h4Shift = iBarShift(_Symbol, g_referenceTimeframeCurrent, refOpenTime, true);
   if(h4Shift < 0) return(false);
   datetime loadedTime = iTime(_Symbol, g_referenceTimeframeCurrent, h4Shift);
   if(loadedTime <= 0) return(false);
   double loadedHigh = iHigh(_Symbol, g_referenceTimeframeCurrent, h4Shift);
   double loadedLow = iLow(_Symbol, g_referenceTimeframeCurrent, h4Shift);
   if(loadedHigh <= 0.0 || loadedLow <= 0.0) return(false);
   refH4BarTime = loadedTime;
   refHigh = loadedHigh;
   refLow = loadedLow;
   return(true);
}

double _SetupSmaValue(int shift)
{
   return(iMA(_Symbol, _Period, MathMax(2, InpSmaPeriod), 0, InpSmaMethod, InpSmaAppliedPrice, shift));
}

bool _TouchesSetupSma(int shift, double smaValue)
{
   if(shift < 0 || shift >= Bars || smaValue <= 0.0) return(false);
   double tol = MathMax(0, InpSmaTouchTolerancePoints) * Point;
   return(Low[shift] <= (smaValue + tol) && High[shift] >= (smaValue - tol));
}

bool _TouchesPriceLevel(int shift, double levelPrice, double tol)
{
   if(shift < 0 || shift >= Bars || levelPrice <= 0.0) return(false);
   return(Low[shift] <= (levelPrice + tol) && High[shift] >= (levelPrice - tol));
}

bool _IsH4TouchRejectionCall(int shift, double levelPrice, double tol)
{
   if(!_TouchesPriceLevel(shift, levelPrice, tol)) return(false);
   if(shift + 1 < Bars && Low[shift + 1] <= (levelPrice + tol)) return(false);
   return(Open[shift] >= (levelPrice - tol) && Close[shift] >= (levelPrice - tol));
}

bool _IsH4TouchRejectionPut(int shift, double levelPrice, double tol)
{
   if(!_TouchesPriceLevel(shift, levelPrice, tol)) return(false);
   if(shift + 1 < Bars && High[shift + 1] >= (levelPrice - tol)) return(false);
   return(Open[shift] <= (levelPrice + tol) && Close[shift] <= (levelPrice + tol));
}

void _AgeH4BreakStates()
{
   if(g_h4LowerBreakActive)
   {
      g_h4LowerBreakBarsLeft--;
      if(g_h4LowerBreakBarsLeft <= 0)
      {
         g_h4LowerBreakActive = false;
         g_h4LowerBreakBarTime = 0;
      }
   }
   if(g_h4UpperBreakActive)
   {
      g_h4UpperBreakBarsLeft--;
      if(g_h4UpperBreakBarsLeft <= 0)
      {
         g_h4UpperBreakActive = false;
         g_h4UpperBreakBarTime = 0;
      }
   }
}

void _ResetH4BreakStates()
{
   g_h4UpperBreakActive = false;
   g_h4LowerBreakActive = false;
   g_h4UpperBreakBarsLeft = 0;
   g_h4LowerBreakBarsLeft = 0;
   g_h4UpperBreakBarTime = 0;
   g_h4LowerBreakBarTime = 0;
}

bool _RegisterH4TouchOnlyCycle(string direction, datetime refH4BarTime)
{
   if(refH4BarTime <= 0) return(false);
   string dir = _NormalizeDirection(direction);
   if(dir == "call")
   {
      if(g_h4LowerBreakBarTime == refH4BarTime)
         return(false);
      g_h4LowerBreakBarTime = refH4BarTime;
      return(true);
   }
   if(dir == "put")
   {
      if(g_h4UpperBreakBarTime == refH4BarTime)
         return(false);
      g_h4UpperBreakBarTime = refH4BarTime;
      return(true);
   }
   return(false);
}

string _CurrentSetupStatusText()
{
   string refName = _ReferenceTimeframeLabel();
   string refLine = refName + " ref: -";
   if(g_referenceH4BarTime > 0 && g_referenceH4High > 0.0 && g_referenceH4Low > 0.0)
      refLine = refName + " ref " + TimeToString(g_referenceH4BarTime, TIME_DATE|TIME_MINUTES) +
                " H=" + DoubleToString(g_referenceH4High, Digits) +
                " L=" + DoubleToString(g_referenceH4Low, Digits);
   string modeLine = (g_h4TouchOnlyModeEnabled ? " | modo: toque " + refName : " | modo: BB+SMA");
   return(refLine + " | conf ref: " + string(g_h4ConfluenceEnabled ? "ON" : "OFF") + modeLine);
}

void _UpdateBollingerVisuals()
{
   int usedBands = 0;
   if(InpDrawBollingerBands)
   {
      int barsToDrawBands = MathMax(10, InpDrawBandsBars);
      int maxBandShift = MathMin(Bars - 2, barsToDrawBands);
      for(int shift = 1; shift <= maxBandShift; shift++)
      {
         datetime t1 = Time[shift + 1];
         datetime t2 = Time[shift];
         double upper1 = iBands(_Symbol, _Period, MathMax(2, InpBollingerPeriod), InpBollingerDeviation, InpBollingerShift, InpBollingerAppliedPrice, MODE_UPPER, shift + 1);
         double upper2 = iBands(_Symbol, _Period, MathMax(2, InpBollingerPeriod), InpBollingerDeviation, InpBollingerShift, InpBollingerAppliedPrice, MODE_UPPER, shift);
         double middle1 = iBands(_Symbol, _Period, MathMax(2, InpBollingerPeriod), InpBollingerDeviation, InpBollingerShift, InpBollingerAppliedPrice, MODE_MAIN, shift + 1);
         double middle2 = iBands(_Symbol, _Period, MathMax(2, InpBollingerPeriod), InpBollingerDeviation, InpBollingerShift, InpBollingerAppliedPrice, MODE_MAIN, shift);
         double lower1 = iBands(_Symbol, _Period, MathMax(2, InpBollingerPeriod), InpBollingerDeviation, InpBollingerShift, InpBollingerAppliedPrice, MODE_LOWER, shift + 1);
         double lower2 = iBands(_Symbol, _Period, MathMax(2, InpBollingerPeriod), InpBollingerDeviation, InpBollingerShift, InpBollingerAppliedPrice, MODE_LOWER, shift);
         _UpsertVisualSegment("H4BB_UPPER_", shift, t1, upper1, t2, upper2, InpUpperBandColor, InpBandLineWidth);
         _UpsertVisualSegment("H4BB_MIDDLE_", shift, t1, middle1, t2, middle2, InpMiddleBandColor, InpBandLineWidth);
         _UpsertVisualSegment("H4BB_LOWER_", shift, t1, lower1, t2, lower2, InpLowerBandColor, InpBandLineWidth);
      }
      usedBands = maxBandShift;
   }
   _DeleteUnusedVisualSegments("H4BB_UPPER_", usedBands, MathMax(InpDrawBandsBars, Bars));
   _DeleteUnusedVisualSegments("H4BB_MIDDLE_", usedBands, MathMax(InpDrawBandsBars, Bars));
   _DeleteUnusedVisualSegments("H4BB_LOWER_", usedBands, MathMax(InpDrawBandsBars, Bars));

   int usedSma = 0;
   if(InpDrawSmaLine)
   {
      int barsToDraw = MathMax(10, InpDrawSmaBars);
      int maxShift = MathMin(Bars - 2, barsToDraw);
      for(int shift = 1; shift <= maxShift; shift++)
      {
         datetime t1 = Time[shift + 1];
         datetime t2 = Time[shift];
         double sma1 = _SetupSmaValue(shift + 1);
         double sma2 = _SetupSmaValue(shift);
         _UpsertVisualSegment("H4SMA_", shift, t1, sma1, t2, sma2, InpSmaColor, InpSmaLineWidth);
      }
      usedSma = maxShift;
   }
   _DeleteUnusedVisualSegments("H4SMA_", usedSma, MathMax(InpDrawSmaBars, Bars));

   int usedH4 = 0;
   if(InpDrawH4WickLevels)
   {
      int totalH4Bars = iBars(_Symbol, g_referenceTimeframeCurrent);
      int maxH4Shift = MathMin(MathMax(0, totalH4Bars - 2), MathMax(1, InpDrawH4LevelCount));
      for(int hShift = 1; hShift <= maxH4Shift; hShift++)
      {
         datetime h4Start = iTime(_Symbol, g_referenceTimeframeCurrent, hShift);
         datetime h4End = iTime(_Symbol, g_referenceTimeframeCurrent, hShift - 1);
         double refHigh = iHigh(_Symbol, g_referenceTimeframeCurrent, hShift + 1);
         double refLow = iLow(_Symbol, g_referenceTimeframeCurrent, hShift + 1);
         _UpsertVisualSegment("H4WICK_UPPER_", hShift, h4Start, refHigh, h4End, refHigh, InpH4WickColor, InpH4WickLineWidth);
         _UpsertVisualSegment("H4WICK_LOWER_", hShift, h4Start, refLow, h4End, refLow, InpH4WickColor, InpH4WickLineWidth);
      }
      usedH4 = maxH4Shift;

      datetime activeH4Start = iTime(_Symbol, g_referenceTimeframeCurrent, 0);
      double prevH4High = iHigh(_Symbol, g_referenceTimeframeCurrent, 1);
      double prevH4Low = iLow(_Symbol, g_referenceTimeframeCurrent, 1);
      int refTfSeconds = PeriodSeconds(g_referenceTimeframeCurrent);
      if(activeH4Start > 0 && prevH4High > 0.0 && prevH4Low > 0.0 && refTfSeconds > 0)
      {
         datetime activeH4End = activeH4Start + refTfSeconds;
         _UpsertVisualSegment("H4WICK_ACTIVE_UPPER_", 0, activeH4Start, prevH4High, activeH4End, prevH4High, InpH4WickColor, InpH4WickLineWidth);
         _UpsertVisualSegment("H4WICK_ACTIVE_LOWER_", 0, activeH4Start, prevH4Low, activeH4End, prevH4Low, InpH4WickColor, InpH4WickLineWidth);
      }
      else
      {
         ObjectDelete(0, "H4WICK_ACTIVE_UPPER_0");
         ObjectDelete(0, "H4WICK_ACTIVE_LOWER_0");
      }
   }
   else
   {
      ObjectDelete(0, "H4WICK_ACTIVE_UPPER_0");
      ObjectDelete(0, "H4WICK_ACTIVE_LOWER_0");
   }
   _DeleteUnusedVisualSegments("H4WICK_UPPER_", usedH4, MathMax(InpDrawH4LevelCount, 40));
   _DeleteUnusedVisualSegments("H4WICK_LOWER_", usedH4, MathMax(InpDrawH4LevelCount, 40));
}

void _DeleteBollingerVisuals()
{
   _DeleteUnusedVisualSegments("H4BB_UPPER_", 0, MathMax(InpDrawBandsBars, Bars));
   _DeleteUnusedVisualSegments("H4BB_MIDDLE_", 0, MathMax(InpDrawBandsBars, Bars));
   _DeleteUnusedVisualSegments("H4BB_LOWER_", 0, MathMax(InpDrawBandsBars, Bars));
   _DeleteUnusedVisualSegments("H4SMA_", 0, MathMax(InpDrawSmaBars, Bars));
   _DeleteUnusedVisualSegments("H4WICK_UPPER_", 0, MathMax(InpDrawH4LevelCount, 40));
   _DeleteUnusedVisualSegments("H4WICK_LOWER_", 0, MathMax(InpDrawH4LevelCount, 40));
   ObjectDelete(0, "H4WICK_ACTIVE_UPPER_0");
   ObjectDelete(0, "H4WICK_ACTIVE_LOWER_0");
   ChartRedraw(0);
}

void _CreateUiLabel(string name, string text, int x, int y, color c, int fontSize)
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
}

void _CreateUiButton(string name, string text, int x, int y, int w, int h, color bg, color fg)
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

void _CreateUiBox(string name, int x, int y, int w, int h, color bg, color border)
{
   if(ObjectFind(0, name) < 0)
      ObjectCreate(0, name, OBJ_RECTANGLE_LABEL, 0, 0, 0);
   ObjectSetInteger(0, name, OBJPROP_CORNER, InpUiCorner);
   ObjectSetInteger(0, name, OBJPROP_XDISTANCE, x);
   ObjectSetInteger(0, name, OBJPROP_YDISTANCE, y);
   ObjectSetInteger(0, name, OBJPROP_XSIZE, w);
   ObjectSetInteger(0, name, OBJPROP_YSIZE, h);
   ObjectSetInteger(0, name, OBJPROP_BGCOLOR, bg);
   ObjectSetInteger(0, name, OBJPROP_BORDER_COLOR, border);
   ObjectSetInteger(0, name, OBJPROP_HIDDEN, false);
   ObjectSetInteger(0, name, OBJPROP_SELECTABLE, false);
   ObjectSetInteger(0, name, OBJPROP_SELECTED, false);
}

void _CreateChartUi()
{
   if(!InpEnableChartUi) return;
   _RefreshChartUi();
}

void _RefreshChartUi()
{
   if(!InpEnableChartUi)
   {
      _DeleteChartUi();
      return;
   }

   int x = InpUiX;
   int y = InpUiY;
   _CreateUiLabel("BB_UI_TITLE", "Setup BB20/2.5 + SMA100 + REF", x, y, clrWhite, 9);
   _CreateUiButton("BB_UI_MODE_TOUCH_RSI",
      "Tendencia fora da BB",
      x,
      y + 16,
      InpUiButtonW,
      InpUiButtonH,
      C'45,45,45',
      clrWhite);
   _CreateUiButton("BB_UI_MODE_TOUCH_PATTERN",
      "Toca SMA 100",
      x,
      y + 16 + InpUiButtonH + 4,
      InpUiButtonW,
      InpUiButtonH,
      C'45,45,45',
      clrWhite);
   _CreateUiButton("BB_UI_MODE_TOUCH_RSI_PATTERN",
      "Sinal Prox Vela",
      x,
      y + 16 + (InpUiButtonH + 4) * 2,
      InpUiButtonW,
      InpUiButtonH,
      C'45,45,45',
      clrWhite);
   _CreateUiLabel("BB_UI_INFO",
      _CurrentSetupStatusText(),
      x,
      y + 16 + (InpUiButtonH + 4) * 3 + 2,
      clrSilver,
      8);
   int trendY = y + 16 + (InpUiButtonH + 4) * 3 + 15;
   int trendW = MathMax(InpUiButtonW + 90, 240);
   _CreateUiBox("BB_UI_TREND_BOX", x - 4, trendY - 2, trendW, 20, C'25,25,25', clrDimGray);
   _CreateUiButton("BB_UI_TREND_TOGGLE",
      (g_h4ConfluenceEnabled ? "Confluencia ref: ON" : "Confluencia ref: OFF"),
      x + trendW + 6,
      trendY - 1,
      132,
      20,
      (g_h4ConfluenceEnabled ? clrDarkGreen : C'55,55,55'),
      clrWhite);
   _CreateUiLabel("BB_UI_TREND",
      "Alta: SMA100 abaixo da banda | Baixa: SMA100 acima da banda",
      x + 4,
      trendY + 2,
      clrGold,
      9);
   _CreateUiLabel("BB_UI_TREND_LOOKBACK_LABEL",
      _TrendStatusText(1),
      x + 4,
      trendY + 22,
      clrWhite,
      8);
   ObjectDelete(0, "BB_UI_TREND_LOOKBACK_DEC");
   ObjectDelete(0, "BB_UI_TREND_LOOKBACK_INC");
   ObjectDelete(0, "BB_UI_FILTER_PRESET");
   _CreateUiLabel("BB_UI_FILTER_INFO",
      _CurrentFilterConfigText(),
      x,
      trendY + 44,
      clrSilver,
      8);
   _CreateUiButton("BB_UI_REFERENCE_TF_TOGGLE",
      "Referencia: " + _ReferenceTimeframeLabel(),
      x,
      trendY + 62,
      InpUiButtonW + 24,
      20,
      C'45,45,45',
      clrWhite);
   _CreateUiButton("BB_UI_H4_TOUCH_ONLY_TOGGLE",
      (g_h4TouchOnlyModeEnabled ? "Apenas toque " + _ReferenceTimeframeLabel() + ": ON" : "Apenas toque " + _ReferenceTimeframeLabel() + ": OFF"),
      x,
      trendY + 86,
      InpUiButtonW + 24,
      20,
      (g_h4TouchOnlyModeEnabled ? clrDarkGreen : C'55,55,55'),
      clrWhite);
   _CreateUiLabel("BB_UI_H4_TOUCH_ONLY_INFO",
      (g_h4TouchOnlyModeEnabled ? "Estatistica somente toque na " + _ReferenceTimeframeLabel() : "Usando BB + SMA como gatilho"),
      x + InpUiButtonW + 32,
      trendY + 89,
      clrSilver,
      8);
   _CreateUiButton("BB_UI_SKIP_CYCLE_TOGGLE",
      (g_skipUntilLossEnabled ? "Skip loss: ON" : "Skip loss: OFF"),
      x,
      trendY + 110,
      InpUiButtonW + 24,
      20,
      (g_skipUntilLossEnabled ? clrDarkGreen : C'55,55,55'),
      clrWhite);
   int skipBoxX = x + InpUiButtonW + 18;
   int skipBoxY = y + 16;
   _CreateUiBox("BB_UI_SKIP_STATUS_BOX", skipBoxX - 6, skipBoxY - 2, 230, 72, C'25,25,25', clrDimGray);
   _CreateUiLabel("BB_UI_SKIP_CYCLE_INFO", _SkipCycleStatusLine1(), skipBoxX, skipBoxY + 1, clrWhite, 8);
   _CreateUiLabel("BB_UI_SKIP_STATE", _SkipCycleStatusLine2(), skipBoxX, skipBoxY + 15, _SkipCycleStateColor(), 8);
   _CreateUiLabel("BB_UI_SKIP_EVAL", _SkipCycleStatusLine3(), skipBoxX, skipBoxY + 29, _SkipCycleEvalColor(), 8);
   _CreateUiLabel("BB_UI_SKIP_ANALYSIS", _SkipCycleStatusLine4(), skipBoxX, skipBoxY + 43, clrWhite, 8);
   _CreateUiLabel("BB_UI_SKIP_LAST", _SkipCycleStatusLine5(), skipBoxX, skipBoxY + 57, clrSilver, 8);
   _CreateUiButton("BB_UI_PRECLOSE_TOGGLE",
      (g_preCloseEnabled ? "Pre-close: ON" : "Pre-close: OFF"),
      x,
      trendY + 134,
      InpUiButtonW + 24,
      20,
      (g_preCloseEnabled ? clrDarkGreen : C'55,55,55'),
      clrWhite);
   _CreateUiLabel("BB_UI_PRECLOSE_INFO",
      _PreCloseStatusText(),
      x + InpUiButtonW + 32,
      trendY + 137,
      clrSilver,
      8);
   _CreateUiButton("BB_UI_NEXT_CANDLE_COLOR_TOGGLE",
      (g_nextCandleColorConfirmEnabled ? "Cor prox vela: ON" : "Cor prox vela: OFF"),
      x,
      trendY + 158,
      InpUiButtonW + 24,
      20,
      (g_nextCandleColorConfirmEnabled ? clrDarkGreen : C'55,55,55'),
      clrWhite);
   _CreateUiLabel("BB_UI_NEXT_CANDLE_COLOR_INFO",
      _NextCandleColorConfirmStatusText(),
      x + InpUiButtonW + 32,
      trendY + 161,
      clrSilver,
      8);
   _CreateUiButton("BB_UI_PANEL_SIGNAL_TOGGLE",
      (g_panelSignalEnabled ? "Envio painel: ON" : "Envio painel: OFF"),
      x,
      trendY + 182,
      InpUiButtonW + 24,
      20,
      (g_panelSignalEnabled ? clrDarkGreen : C'55,55,55'),
      clrWhite);
   _CreateUiLabel("BB_UI_PANEL_SIGNAL_INFO",
      (g_panelSignalEnabled ? "Painel ativo | fonte h4_wick_sma100" : "Envio ao painel desligado"),
      x + InpUiButtonW + 32,
      trendY + 185,
      clrSilver,
      8);

   if(InpEnableScorePanel)
   {
      int scoreY = trendY + 210;
      int panelW = MathMax(InpUiButtonW + 55, 210);
      int panelH = 50;
      _CreateUiBox("BB_UI_SCORE_LOCAL_BOX", x - 4, scoreY - 2, panelW, panelH, C'20,20,20', clrDimGray);
      _CreateUiLabel("BB_UI_SCORE_LOCAL_TITLE", "Placar do ativo", x + 4, scoreY + 2, clrWhite, 9);
      _CreateUiLabel("BB_UI_SCORE_LOCAL_L1", _ScoreLine1(g_scoreWins, g_scoreLosses), x + 8, scoreY + 18, clrWhite, 9);
      _CreateUiLabel("BB_UI_SCORE_LOCAL_L2", _ScoreLine2(g_scoreDraws, g_scoreSignals), x + 8, scoreY + 32, clrGainsboro, 9);

      int globalY = scoreY + panelH + 8;
      int gw = 0, gl = 0, gd = 0, gs = 0;
      _GetGlobalScores(gw, gl, gd, gs);
      _CreateUiBox("BB_UI_SCORE_GLOBAL_BOX", x - 4, globalY - 2, panelW, panelH, C'20,20,20', clrDimGray);
      _CreateUiLabel("BB_UI_SCORE_GLOBAL_TITLE", "Placar geral abertos", x + 4, globalY + 2, clrWhite, 9);
      _CreateUiLabel("BB_UI_SCORE_GLOBAL_L1", _ScoreLine1(gw, gl), x + 8, globalY + 18, clrWhite, 9);
      _CreateUiLabel("BB_UI_SCORE_GLOBAL_L2", _GlobalScoreLine2(gw, gl, gd, gs), x + 8, globalY + 32, clrGainsboro, 9);

      int patternWins[BB_PATTERN_SCORE_COUNT];
      int patternLosses[BB_PATTERN_SCORE_COUNT];
      int patternDraws[BB_PATTERN_SCORE_COUNT];
      int patternSignals[BB_PATTERN_SCORE_COUNT];
      _GetGlobalPatternScores(patternWins, patternLosses, patternDraws, patternSignals);

      int patternGlobalY = globalY + panelH + 8;
      int patternPanelW = MathMax(InpUiButtonW + 120, 275);
      int visiblePatternLines = 0;
      for(int i = 0; i < BB_PATTERN_SCORE_COUNT; i++)
      {
         if(patternSignals[i] > 0)
            visiblePatternLines++;
      }
      int patternPanelH = 36 + MathMax(1, visiblePatternLines) * 14;
      _CreateUiBox("BB_UI_SCORE_PATTERN_BOX", x - 4, patternGlobalY - 2, patternPanelW, patternPanelH, C'20,20,20', clrDimGray);
      _CreateUiLabel("BB_UI_SCORE_PATTERN_TITLE", "Placar geral por padrao", x + 4, patternGlobalY + 2, clrWhite, 9);

      int lineY = patternGlobalY + 18;
      int lineIndex = 0;
      ObjectDelete(0, "BB_UI_SCORE_PATTERN_EMPTY");
      for(int p = 0; p < BB_PATTERN_SCORE_COUNT; p++)
      {
         if(patternSignals[p] <= 0)
            continue;
         _CreateUiLabel("BB_UI_SCORE_PATTERN_L" + IntegerToString(lineIndex),
            _PatternScoreLine(p, patternWins[p], patternLosses[p], patternDraws[p], patternSignals[p]),
            x + 8,
            lineY,
            clrGainsboro,
            8);
         lineY += 14;
         lineIndex++;
      }
      if(lineIndex == 0)
         _CreateUiLabel("BB_UI_SCORE_PATTERN_EMPTY", "Aguardando sinais por padrao", x + 8, lineY, clrSilver, 8);
      for(int extra = lineIndex; extra < BB_PATTERN_SCORE_COUNT; extra++)
         ObjectDelete(0, "BB_UI_SCORE_PATTERN_L" + IntegerToString(extra));
   }
   else
      _DeleteScoreUi();
}

void _DeleteChartUi()
{
   ObjectDelete(0, "BB_UI_TITLE");
   ObjectDelete(0, "BB_UI_MODE_TOUCH_RSI");
   ObjectDelete(0, "BB_UI_MODE_TOUCH_PATTERN");
   ObjectDelete(0, "BB_UI_MODE_TOUCH_RSI_PATTERN");
   ObjectDelete(0, "BB_UI_INFO");
   ObjectDelete(0, "BB_UI_TREND_BOX");
   ObjectDelete(0, "BB_UI_TREND_TOGGLE");
   ObjectDelete(0, "BB_UI_TREND");
   ObjectDelete(0, "BB_UI_TREND_LOOKBACK_LABEL");
   ObjectDelete(0, "BB_UI_TREND_LOOKBACK_DEC");
   ObjectDelete(0, "BB_UI_TREND_LOOKBACK_INC");
   ObjectDelete(0, "BB_UI_FILTER_PRESET");
   ObjectDelete(0, "BB_UI_FILTER_INFO");
   ObjectDelete(0, "BB_UI_REFERENCE_TF_TOGGLE");
   ObjectDelete(0, "BB_UI_H4_TOUCH_ONLY_TOGGLE");
   ObjectDelete(0, "BB_UI_H4_TOUCH_ONLY_INFO");
   ObjectDelete(0, "BB_UI_SKIP_CYCLE_TOGGLE");
   ObjectDelete(0, "BB_UI_SKIP_STATUS_BOX");
   ObjectDelete(0, "BB_UI_SKIP_CYCLE_INFO");
   ObjectDelete(0, "BB_UI_SKIP_STATE");
   ObjectDelete(0, "BB_UI_SKIP_EVAL");
   ObjectDelete(0, "BB_UI_SKIP_ANALYSIS");
   ObjectDelete(0, "BB_UI_SKIP_LAST");
   ObjectDelete(0, "BB_UI_PRECLOSE_TOGGLE");
   ObjectDelete(0, "BB_UI_PRECLOSE_INFO");
   ObjectDelete(0, "BB_UI_NEXT_CANDLE_COLOR_TOGGLE");
   ObjectDelete(0, "BB_UI_NEXT_CANDLE_COLOR_INFO");
   ObjectDelete(0, "BB_UI_PANEL_SIGNAL_TOGGLE");
   ObjectDelete(0, "BB_UI_PANEL_SIGNAL_INFO");
   _DeleteScoreUi();
}

void _RebuildSignalVisuals()
{
   _DeleteObjectsByPrefix("BB_SIG_");
   _DeleteObjectsByPrefix("BB_PAT_");
   _DeleteObjectsByPrefix("BB_TOUCH_");
   _ResetLocalScores();
   _ResetH4BreakStates();
   _UpdateBollingerVisuals();
   if(InpBackfillVisualsOnInit)
      _BackfillHistoricalVisuals();
   _SyncGlobalScoreboard();
   _RefreshChartUi();
   ChartRedraw(0);
}

void _SetSignalMode(ENUM_BB_SIGNAL_MODE newMode, bool redraw)
{
   if(g_signalModeCurrent == newMode)
   {
      _SyncGlobalScoreboard();
      _RefreshChartUi();
      _BroadcastScoreboardRefresh();
      _BroadcastConfigRefresh();
      return;
   }

   g_signalModeCurrent = newMode;
   GlobalVariableSet(_SharedSignalModeKey(), (double)g_signalModeCurrent);
   if(InpEnableLog)
      Print("UI: modo do sinal alterado para ", _SignalModeName(g_signalModeCurrent));
   _RefreshChartUi();
   if(redraw)
      _RebuildSignalVisuals();
   _BroadcastScoreboardRefresh();
   _BroadcastConfigRefresh();
}

string _SignalModeName(ENUM_BB_SIGNAL_MODE mode)
{
   if(mode == BB_SIGNAL_TOUCH_RSI) return("toque+rsi");
   if(mode == BB_SIGNAL_TOUCH_PATTERN) return("toque+padrao");
   return("toque+rsi+padrao");
}

string _SharedSignalModeKey()
{
   return("BB_CFG_SIGNAL_MODE");
}

bool _LoadSharedSignalMode()
{
   string key = _SharedSignalModeKey();
   int current = (int)g_signalModeCurrent;
   if(!GlobalVariableCheck(key))
   {
      GlobalVariableSet(key, current);
      return(false);
   }

   int shared = (int)MathRound(GlobalVariableGet(key));
   if(shared < (int)BB_SIGNAL_TOUCH_RSI || shared > (int)BB_SIGNAL_TOUCH_RSI_PATTERN)
      shared = (int)InpSignalMode;
   if(shared == current) return(false);

   g_signalModeCurrent = (ENUM_BB_SIGNAL_MODE)shared;
   return(true);
}

string _FilterPresetName(ENUM_BB_FILTER_PRESET preset)
{
   if(preset == BB_FILTER_PRESET_M5) return("M5");
   return("M15");
}

string _CurrentFilterConfigText()
{
   return("BB " + IntegerToString(InpBollingerPeriod) + "/" + DoubleToString(InpBollingerDeviation, 1) +
          " | SMA " + IntegerToString(InpSmaPeriod) +
          " | Setup M5 | Ref " + _ReferenceTimeframeLabel());
}

string _SkipCycleStateLabel(int st)
{
   if(st == BB_SKIP_SEND_NEXT) return("SEND_NEXT");
   return("WAIT_LOSS");
}

int _GetSkipCycleState()
{
   string key = _SharedSkipCycleStateKey();
   if(!GlobalVariableCheck(key))
   {
      GlobalVariableSet(key, BB_SKIP_WAIT_LOSS);
      return(BB_SKIP_WAIT_LOSS);
   }
   return((int)MathRound(GlobalVariableGet(key)));
}

void _SetSkipCycleState(int st)
{
   GlobalVariableSet(_SharedSkipCycleStateKey(), double(st));
}

int _SkipCycleNextStateFromResult(string resultValue)
{
   string resultNorm = _ToLower(StringTrimLeft(StringTrimRight(resultValue)));
   if(resultNorm == "loss") return(BB_SKIP_SEND_NEXT);
   return(BB_SKIP_WAIT_LOSS);
}

string _SkipCycleStatusText()
{
   if(!g_skipUntilLossEnabled) return("Skip loss: OFF");
   return("Skip loss: ON | " + _SkipCycleStateLabel(_GetSkipCycleState()) +
          (_SharedSkipCyclePendingActive() ? " | avaliando" : ""));
}

string _FmtMMSS(int seconds)
{
   int s = MathMax(0, seconds);
   int mm = s / 60;
   int ss = s % 60;
   return(StringFormat("%02d:%02d", mm, ss));
}

bool _AnyEvaluationPendingLocal()
{
   return(g_pendingActive || g_skipPendingActive);
}

int _EvaluationRemainingSeconds()
{
   datetime barTime = 0;
   if(g_skipPendingActive)
      barTime = g_skipPendingEntryBarTime;
   else if(g_pendingActive)
      barTime = g_pendingEntryBarTime;
   if(barTime <= 0) return(-1);
   return((int)((barTime + _CurrentTfSeconds()) - TimeCurrent()));
}

string _SkipCycleStatusLine1()
{
   return("SkipUntilLoss: " + string(g_skipUntilLossEnabled ? "ON" : "OFF"));
}

string _SkipCycleStatusLine2()
{
   if(!g_skipUntilLossEnabled) return("Estado: NORMAL");
   return("Estado: " + _SkipCycleStateLabel(_GetSkipCycleState()));
}

color _SkipCycleStateColor()
{
   if(!g_skipUntilLossEnabled) return(clrSilver);
   return(_GetSkipCycleState() == BB_SKIP_SEND_NEXT ? clrLime : clrTomato);
}

string _SkipCycleStatusLine3()
{
   bool localPending = _AnyEvaluationPendingLocal();
   bool sharedPending = _SharedSkipCyclePendingActive();
   string line = "Avaliando: " + string((localPending || sharedPending) ? "SIM" : "NAO");
   int rem = _EvaluationRemainingSeconds();
   if(rem >= 0)
      line += "  Fecha em " + _FmtMMSS(rem);
   else if(sharedPending)
      line += "  outro grafico";
   return(line);
}

color _SkipCycleEvalColor()
{
   if(_AnyEvaluationPendingLocal() || _SharedSkipCyclePendingActive())
      return(clrGold);
   return(clrSilver);
}

string _SkipCycleStatusLine4()
{
   if(g_skipPendingActive)
   {
      string mode = (g_skipPendingSent ? "sent" : "virtual");
      string patt = (StringLen(g_skipPendingPattern) > 0 ? " " + _PatternShortLabel(g_skipPendingPattern) : "");
      return("Em analise: " + _Symbol + " " + _GetTimeframeString() + " " +
             (g_skipPendingIsCall ? "CALL" : "PUT") + patt + " [" + mode + "]");
   }
   if(g_pendingActive)
   {
      string patt2 = (StringLen(g_pendingPattern) > 0 ? " " + _PatternShortLabel(g_pendingPattern) : "");
      return("Em analise: " + _Symbol + " " + _GetTimeframeString() + " " +
             (g_pendingIsCall ? "CALL" : "PUT") + patt2 + " [sent]");
   }
   if(_SharedSkipCyclePendingActive())
      return("Em analise: outro grafico");
   return("Em analise: nenhum");
}

string _SkipCycleStatusLine5()
{
   if(StringLen(g_skipLastResult) == 0) return("Ultimo: -");
   return("Ultimo: " + g_skipLastResult +
          (StringLen(g_skipLastSymbol) > 0 ? " " + g_skipLastSymbol : "") +
          " [" + (g_skipLastSent ? "sent" : "virtual") + "]");
}

string _PreCloseStatusText()
{
   return("Pre-close: " + string(g_preCloseEnabled ? "ON" : "OFF") +
          " | Lead: " + IntegerToString(MathMax(1, InpPreCloseLeadSeconds)) + "s");
}

void _ApplyFilterPreset(ENUM_BB_FILTER_PRESET preset)
{
   g_filterPresetCurrent = preset;
   if(preset == BB_FILTER_PRESET_M5)
   {
      g_rsiOversoldCurrent = 28.0;
      g_rsiOverboughtCurrent = 72.0;
      g_bandNearToleranceCurrent = 4;
      g_bandMinPenetrationCurrent = 0;
      return;
   }

   g_rsiOversoldCurrent = InpRsiOversold;
   g_rsiOverboughtCurrent = InpRsiOverbought;
   g_bandNearToleranceCurrent = InpBandNearTolerancePoints;
   g_bandMinPenetrationCurrent = InpBandMinPenetrationPoints;
}

void _CreatePatternToggleButton(string name, string text, int x, int y, int w, bool enabled, bool bullishBias)
{
   color bg = C'45,45,45';
   if(enabled)
      bg = (bullishBias ? clrDarkGreen : clrFireBrick);
   _CreateUiButton(name, text, x, y, w, InpUiButtonH, bg, clrWhite);
}

void _LoadPatternTogglesFromInputs()
{
   g_enableBullishEngulfing = InpEnableBullishEngulfing;
   g_enableBearishEngulfing = InpEnableBearishEngulfing;
   g_enableHammer = InpEnableHammer;
   g_enableShootingStar = InpEnableShootingStar;
   g_enableDoji = InpEnableDoji;
   g_enablePiercingLine = InpEnablePiercingLine;
   g_enableDarkCloudCover = InpEnableDarkCloudCover;
   g_enableMorningStar = InpEnableMorningStar;
   g_enableEveningStar = InpEnableEveningStar;
}

int _PatternToggleMask()
{
   int mask = 0;
   if(g_enableBullishEngulfing)   mask |= 1;
   if(g_enableBearishEngulfing)   mask |= 2;
   if(g_enableHammer)             mask |= 4;
   if(g_enableShootingStar)       mask |= 8;
   if(g_enableDoji)               mask |= 16;
   if(g_enablePiercingLine)       mask |= 32;
   if(g_enableDarkCloudCover)     mask |= 64;
   if(g_enableMorningStar)        mask |= 128;
   if(g_enableEveningStar)        mask |= 256;
   return(mask);
}

void _ApplyPatternToggleMask(int mask)
{
   g_enableBullishEngulfing = ((mask & 1) != 0);
   g_enableBearishEngulfing = ((mask & 2) != 0);
   g_enableHammer = ((mask & 4) != 0);
   g_enableShootingStar = ((mask & 8) != 0);
   g_enableDoji = ((mask & 16) != 0);
   g_enablePiercingLine = ((mask & 32) != 0);
   g_enableDarkCloudCover = ((mask & 64) != 0);
   g_enableMorningStar = ((mask & 128) != 0);
   g_enableEveningStar = ((mask & 256) != 0);
}

bool _HandlePatternToggleClick(string name)
{
   if(name == "BB_UI_PAT_BULL_ENG")
   {
      _TogglePatternFlag(g_enableBullishEngulfing, "engolfo de alta");
      return(true);
   }
   if(name == "BB_UI_PAT_BEAR_ENG")
   {
      _TogglePatternFlag(g_enableBearishEngulfing, "engolfo de baixa");
      return(true);
   }
   if(name == "BB_UI_PAT_HAMMER")
   {
      _TogglePatternFlag(g_enableHammer, "martelo");
      return(true);
   }
   if(name == "BB_UI_PAT_STAR")
   {
      _TogglePatternFlag(g_enableShootingStar, "estrela cadente");
      return(true);
   }
   if(name == "BB_UI_PAT_DOJI")
   {
      _TogglePatternFlag(g_enableDoji, "doji");
      return(true);
   }
   if(name == "BB_UI_PAT_PIERCING")
   {
      _TogglePatternFlag(g_enablePiercingLine, "piercing line");
      return(true);
   }
   if(name == "BB_UI_PAT_DARK")
   {
      _TogglePatternFlag(g_enableDarkCloudCover, "dark cloud cover");
      return(true);
   }
   if(name == "BB_UI_PAT_MORNING")
   {
      _TogglePatternFlag(g_enableMorningStar, "morning star");
      return(true);
   }
   if(name == "BB_UI_PAT_EVENING")
   {
      _TogglePatternFlag(g_enableEveningStar, "evening star");
      return(true);
   }
   return(false);
}

void _TogglePatternFlag(bool &flag, string label)
{
   flag = !flag;
   GlobalVariableSet(_SharedPatternToggleMaskKey(), _PatternToggleMask());
   if(InpEnableLog)
      Print("UI: padrao ", label, " = ", (flag ? "ON" : "OFF"));
   _RebuildSignalVisuals();
   _BroadcastConfigRefresh();
}

void _ToggleH4Confluence()
{
   g_h4ConfluenceEnabled = !g_h4ConfluenceEnabled;
   GlobalVariableSet(_SharedH4ConfluenceEnabledKey(), (g_h4ConfluenceEnabled ? 1.0 : 0.0));
   if(InpEnableLog)
      Print("UI: confluencia H4 = ", (g_h4ConfluenceEnabled ? "ON" : "OFF"));
   _RebuildSignalVisuals();
   _BroadcastConfigRefresh();
}

string _SharedTrendLookbackKey()
{
   return("BB_CFG_TREND_LOOKBACK");
}

string _SharedH4ConfluenceEnabledKey()
{
   return("BB_CFG_H4_CONFLUENCE_ENABLED");
}

string _SharedFilterPresetKey()
{
   return("BB_CFG_FILTER_PRESET");
}

string _SharedPatternToggleMaskKey()
{
   return("BB_CFG_PATTERN_MASK");
}

string _SharedSkipUntilLossEnabledKey()
{
   return("BB_CFG_SKIP_UNTIL_LOSS_ENABLED");
}

string _SharedSkipCycleStateKey()
{
   return("BB_SKIP_CYCLE_STATE");
}

string _SharedSkipCyclePendingKey()
{
   return("BB_SKIP_CYCLE_PENDING_UNTIL");
}

string _SharedPreCloseEnabledKey()
{
   return("BB_CFG_PRECLOSE_ENABLED");
}

string _SharedNextCandleColorConfirmEnabledKey()
{
   return("BB_CFG_NEXT_CANDLE_COLOR_CONFIRM_ENABLED");
}

string _SharedPanelSignalEnabledKey()
{
   return("BB_CFG_PANEL_SIGNAL_ENABLED_H4WICK");
}

string _SharedH4TouchOnlyModeEnabledKey()
{
   return("BB_CFG_H4_TOUCH_ONLY_ENABLED");
}

string _SharedReferenceTimeframeKey()
{
   return("BB_CFG_REFERENCE_TIMEFRAME");
}

ENUM_TIMEFRAMES _NormalizeReferenceTimeframe(ENUM_TIMEFRAMES tf)
{
   if(tf == PERIOD_H1) return(PERIOD_H1);
   return(PERIOD_H4);
}

string _ReferenceTimeframeLabel()
{
   return(_NormalizeTf(IntegerToString((int)g_referenceTimeframeCurrent)));
}

bool _LoadSharedTrendLookback()
{
   string key = _SharedTrendLookbackKey();
   int current = MathMax(1, g_trendSlopeLookbackCurrent);
   if(!GlobalVariableCheck(key))
   {
      GlobalVariableSet(key, current);
      return(false);
   }
   int shared = MathMax(1, (int)GlobalVariableGet(key));
   if(shared == current) return(false);
   g_trendSlopeLookbackCurrent = shared;
   return(true);
}

bool _LoadSharedH4ConfluenceEnabled()
{
   string key = _SharedH4ConfluenceEnabledKey();
   bool current = g_h4ConfluenceEnabled;
   if(!GlobalVariableCheck(key))
   {
      GlobalVariableSet(key, (current ? 1.0 : 0.0));
      return(false);
   }

   bool shared = (MathRound(GlobalVariableGet(key)) != 0);
   if(shared == current) return(false);
   g_h4ConfluenceEnabled = shared;
   return(true);
}

bool _LoadSharedFilterPreset()
{
   string key = _SharedFilterPresetKey();
   int current = (int)g_filterPresetCurrent;
   if(!GlobalVariableCheck(key))
   {
      GlobalVariableSet(key, current);
      return(false);
   }

   int shared = (int)GlobalVariableGet(key);
   if(shared != (int)BB_FILTER_PRESET_M5)
      shared = (int)BB_FILTER_PRESET_M15;
   if(shared == current) return(false);

   _ApplyFilterPreset((ENUM_BB_FILTER_PRESET)shared);
   return(true);
}

bool _LoadSharedPatternToggles()
{
   string key = _SharedPatternToggleMaskKey();
   int current = _PatternToggleMask();
   if(!GlobalVariableCheck(key))
   {
      GlobalVariableSet(key, current);
      return(false);
   }

   int shared = (int)MathRound(GlobalVariableGet(key));
   if(shared == current) return(false);
   _ApplyPatternToggleMask(shared);
   return(true);
}

bool _LoadSharedSkipUntilLossEnabled()
{
   string key = _SharedSkipUntilLossEnabledKey();
   bool current = g_skipUntilLossEnabled;
   if(!GlobalVariableCheck(key))
   {
      GlobalVariableSet(key, (current ? 1.0 : 0.0));
      return(false);
   }

   bool shared = (MathRound(GlobalVariableGet(key)) != 0);
   if(shared == current) return(false);
   g_skipUntilLossEnabled = shared;
   if(!g_skipUntilLossEnabled)
   {
      _ClearLocalSkipCyclePending();
      _ClearSharedSkipCyclePending();
      _SetSkipCycleState(BB_SKIP_WAIT_LOSS);
   }
   return(true);
}

bool _LoadSharedPreCloseEnabled()
{
   string key = _SharedPreCloseEnabledKey();
   bool current = g_preCloseEnabled;
   if(!GlobalVariableCheck(key))
   {
      GlobalVariableSet(key, (current ? 1.0 : 0.0));
      return(false);
   }

   bool shared = (MathRound(GlobalVariableGet(key)) != 0);
   if(shared == current) return(false);
   g_preCloseEnabled = shared;
   return(true);
}

bool _LoadSharedNextCandleColorConfirmEnabled()
{
   string key = _SharedNextCandleColorConfirmEnabledKey();
   bool current = g_nextCandleColorConfirmEnabled;
   if(!GlobalVariableCheck(key))
   {
      GlobalVariableSet(key, (current ? 1.0 : 0.0));
      return(false);
   }

   bool shared = (MathRound(GlobalVariableGet(key)) != 0);
   if(shared == current) return(false);
   g_nextCandleColorConfirmEnabled = shared;
   if(!g_nextCandleColorConfirmEnabled)
      _ClearNextCandleColorPending();
   return(true);
}

bool _LoadSharedPanelSignalEnabled()
{
   string key = _SharedPanelSignalEnabledKey();
   bool current = g_panelSignalEnabled;
   if(!GlobalVariableCheck(key))
   {
      GlobalVariableSet(key, (current ? 1.0 : 0.0));
      return(false);
   }

   bool shared = (GlobalVariableGet(key) > 0.5);
   if(shared == current) return(false);
   g_panelSignalEnabled = shared;
   return(true);
}

bool _LoadSharedH4TouchOnlyModeEnabled()
{
   string key = _SharedH4TouchOnlyModeEnabledKey();
   bool current = g_h4TouchOnlyModeEnabled;
   if(!GlobalVariableCheck(key))
   {
      GlobalVariableSet(key, (current ? 1.0 : 0.0));
      return(false);
   }

   bool shared = (GlobalVariableGet(key) > 0.5);
   if(shared == current) return(false);
   g_h4TouchOnlyModeEnabled = shared;
   return(true);
}

bool _LoadSharedReferenceTimeframe()
{
   string key = _SharedReferenceTimeframeKey();
   int current = (int)_NormalizeReferenceTimeframe(g_referenceTimeframeCurrent);
   if(!GlobalVariableCheck(key))
   {
      GlobalVariableSet(key, current);
      return(false);
   }

   ENUM_TIMEFRAMES shared = _NormalizeReferenceTimeframe((ENUM_TIMEFRAMES)(int)MathRound(GlobalVariableGet(key)));
   if((int)shared == current) return(false);
   g_referenceTimeframeCurrent = shared;
   return(true);
}

bool _SharedSkipCyclePendingActive()
{
   string key = _SharedSkipCyclePendingKey();
   if(!GlobalVariableCheck(key)) return(false);
   double activeUntil = GlobalVariableGet(key);
   if(activeUntil <= 0.0)
   {
      GlobalVariableDel(key);
      return(false);
   }
   if(TimeCurrent() > 0 && activeUntil < (double)TimeCurrent())
   {
      GlobalVariableDel(key);
      return(false);
   }
   return(true);
}

void _ClearSharedSkipCyclePending()
{
   GlobalVariableDel(_SharedSkipCyclePendingKey());
}

void _ClearLocalSkipCyclePending()
{
   g_skipPendingActive = false;
   g_skipPendingSent = false;
   g_skipPendingIsCall = false;
   g_skipPendingEntryPrice = 0.0;
   g_skipPendingEntryBarTime = 0;
   g_skipPendingSignalTs = 0;
   g_skipPendingSignalKey = "";
   g_skipPendingSignalTf = "";
   g_skipPendingFonte = "";
   g_skipPendingPattern = "";
}

int _CurrentTfSeconds()
{
   int seconds = PeriodSeconds(_Period);
   if(seconds > 0) return(seconds);
   return(MathMax(60, Period() * 60));
}

void _StartSkipCyclePending(bool sent, bool isCall, double entryPrice, datetime entryBarTime, datetime signalTs, string signalKey, string signalTf, string fonte, string pattern)
{
   g_skipPendingActive = true;
   g_skipPendingSent = sent;
   g_skipPendingIsCall = isCall;
   g_skipPendingEntryPrice = entryPrice;
   g_skipPendingEntryBarTime = entryBarTime;
   g_skipPendingSignalTs = signalTs;
   g_skipPendingSignalKey = signalKey;
   g_skipPendingSignalTf = signalTf;
   g_skipPendingFonte = fonte;
   g_skipPendingPattern = pattern;
   datetime activeUntil = (entryBarTime > 0 ? entryBarTime + _CurrentTfSeconds() + 120 : TimeCurrent() + _CurrentTfSeconds() + 120);
   GlobalVariableSet(_SharedSkipCyclePendingKey(), double(activeUntil));
}

void _ToggleFilterPreset()
{
   ENUM_BB_FILTER_PRESET nextPreset = (g_filterPresetCurrent == BB_FILTER_PRESET_M15 ? BB_FILTER_PRESET_M5 : BB_FILTER_PRESET_M15);
   _ApplyFilterPreset(nextPreset);
   GlobalVariableSet(_SharedFilterPresetKey(), (double)g_filterPresetCurrent);
   if(InpEnableLog)
      Print("UI: preset de filtros = ", _FilterPresetName(g_filterPresetCurrent),
            " | ", _CurrentFilterConfigText());
   _RebuildSignalVisuals();
   _BroadcastConfigRefresh();
}

void _ToggleSkipUntilLossCycle()
{
   g_skipUntilLossEnabled = !g_skipUntilLossEnabled;
   GlobalVariableSet(_SharedSkipUntilLossEnabledKey(), (g_skipUntilLossEnabled ? 1.0 : 0.0));
   if(g_skipUntilLossEnabled)
      _SetSkipCycleState(BB_SKIP_WAIT_LOSS);
   else
   {
      _SetSkipCycleState(BB_SKIP_WAIT_LOSS);
      _ClearSharedSkipCyclePending();
      _ClearLocalSkipCyclePending();
   }
   if(InpEnableLog)
      Print("UI: skip loss = ", (g_skipUntilLossEnabled ? "ON" : "OFF"),
            " | estado=", _SkipCycleStateLabel(_GetSkipCycleState()));
   _RebuildSignalVisuals();
   _BroadcastConfigRefresh();
}

void _TogglePreClose()
{
   g_preCloseEnabled = !g_preCloseEnabled;
   GlobalVariableSet(_SharedPreCloseEnabledKey(), (g_preCloseEnabled ? 1.0 : 0.0));
   if(InpEnableLog)
      Print("UI: pre-close = ", (g_preCloseEnabled ? "ON" : "OFF"),
            " | lead=", IntegerToString(MathMax(1, InpPreCloseLeadSeconds)), "s");
   _RefreshChartUi();
   _BroadcastConfigRefresh();
}

void _ToggleNextCandleColorConfirm()
{
   g_nextCandleColorConfirmEnabled = !g_nextCandleColorConfirmEnabled;
   GlobalVariableSet(_SharedNextCandleColorConfirmEnabledKey(), (g_nextCandleColorConfirmEnabled ? 1.0 : 0.0));
   if(!g_nextCandleColorConfirmEnabled)
      _ClearNextCandleColorPending();
   if(InpEnableLog)
      Print("UI: cor da proxima vela = ", (g_nextCandleColorConfirmEnabled ? "ON" : "OFF"));
   _RebuildSignalVisuals();
   _BroadcastConfigRefresh();
}

void _TogglePanelSignal()
{
   g_panelSignalEnabled = !g_panelSignalEnabled;
   GlobalVariableSet(_SharedPanelSignalEnabledKey(), (g_panelSignalEnabled ? 1.0 : 0.0));
   if(InpEnableLog)
      Print("UI: envio ao painel = ", (g_panelSignalEnabled ? "ON" : "OFF"));
   _RefreshChartUi();
   _BroadcastConfigRefresh();
}

void _ToggleH4TouchOnlyMode()
{
   g_h4TouchOnlyModeEnabled = !g_h4TouchOnlyModeEnabled;
   GlobalVariableSet(_SharedH4TouchOnlyModeEnabledKey(), (g_h4TouchOnlyModeEnabled ? 1.0 : 0.0));
   if(InpEnableLog)
      Print("UI: apenas toque na referencia ", _ReferenceTimeframeLabel(), " = ", (g_h4TouchOnlyModeEnabled ? "ON" : "OFF"));
   _RebuildSignalVisuals();
   _BroadcastConfigRefresh();
}

void _ToggleReferenceTimeframe()
{
   g_referenceTimeframeCurrent = (g_referenceTimeframeCurrent == PERIOD_H4 ? PERIOD_H1 : PERIOD_H4);
   g_referenceTimeframeCurrent = _NormalizeReferenceTimeframe(g_referenceTimeframeCurrent);
   GlobalVariableSet(_SharedReferenceTimeframeKey(), (double)g_referenceTimeframeCurrent);
   if(InpEnableLog)
      Print("UI: timeframe de referencia = ", _ReferenceTimeframeLabel());
   _RebuildSignalVisuals();
   _BroadcastConfigRefresh();
}

void _AdjustTrendLookback(int delta)
{
   int next = MathMax(5, MathMin(300, g_trendSlopeLookbackCurrent + delta));
   if(next == g_trendSlopeLookbackCurrent)
   {
      _RefreshChartUi();
      return;
   }
   g_trendSlopeLookbackCurrent = next;
   GlobalVariableSet(_SharedTrendLookbackKey(), g_trendSlopeLookbackCurrent);
   if(InpEnableLog)
      Print("UI: candles da tendencia = ", g_trendSlopeLookbackCurrent);
   _RebuildSignalVisuals();
   _BroadcastConfigRefresh();
}

void _DeleteObjectsByPrefix(string prefix)
{
   int total = ObjectsTotal();
   for(int i = total - 1; i >= 0; i--)
   {
      string name = ObjectName(i);
      if(StringFind(name, prefix) == 0)
         ObjectDelete(name);
   }
}

void _DeleteScoreUi()
{
   ObjectDelete(0, "BB_UI_SCORE_LOCAL_BOX");
   ObjectDelete(0, "BB_UI_SCORE_LOCAL_TITLE");
   ObjectDelete(0, "BB_UI_SCORE_LOCAL_L1");
   ObjectDelete(0, "BB_UI_SCORE_LOCAL_L2");
   ObjectDelete(0, "BB_UI_SCORE_GLOBAL_BOX");
   ObjectDelete(0, "BB_UI_SCORE_GLOBAL_TITLE");
   ObjectDelete(0, "BB_UI_SCORE_GLOBAL_L1");
   ObjectDelete(0, "BB_UI_SCORE_GLOBAL_L2");
   ObjectDelete(0, "BB_UI_SCORE_PATTERN_BOX");
   ObjectDelete(0, "BB_UI_SCORE_PATTERN_TITLE");
   ObjectDelete(0, "BB_UI_SCORE_PATTERN_EMPTY");
   for(int i = 0; i < BB_PATTERN_SCORE_COUNT; i++)
      ObjectDelete(0, "BB_UI_SCORE_PATTERN_L" + IntegerToString(i));
}

void _ResetLocalScores()
{
   g_scoreWins = 0;
   g_scoreLosses = 0;
   g_scoreDraws = 0;
   g_scoreSignals = 0;
   for(int i = 0; i < BB_PATTERN_SCORE_COUNT; i++)
   {
      g_patternWins[i] = 0;
      g_patternLosses[i] = 0;
      g_patternDraws[i] = 0;
      g_patternSignals[i] = 0;
   }
}

int _PatternScoreIndex(string pattern)
{
   string p = _ToLower(StringTrimLeft(StringTrimRight(pattern)));
   if(p == "bullish_engulfing") return(0);
   if(p == "bearish_engulfing") return(1);
   if(p == "hammer") return(2);
   if(p == "shooting_star") return(3);
   if(p == "doji") return(4);
   if(p == "piercing_line") return(5);
   if(p == "dark_cloud_cover") return(6);
   if(p == "morning_star") return(7);
   if(p == "evening_star") return(8);
   if(p == "rsi") return(9);
   if(p == "bb_sma") return(10);
   if(p == "bb_sma_h4") return(11);
   if(p == "h4_touch_only") return(12);
   return(-1);
}

string _PatternScoreLabel(int patternIndex)
{
   if(patternIndex == 0) return("Engolfo alta");
   if(patternIndex == 1) return("Engolfo baixa");
   if(patternIndex == 2) return("Martelo");
   if(patternIndex == 3) return("Estrela cadente");
   if(patternIndex == 4) return("Doji");
   if(patternIndex == 5) return("Piercing line");
   if(patternIndex == 6) return("Dark cloud");
   if(patternIndex == 7) return("Morning star");
   if(patternIndex == 8) return("Evening star");
   if(patternIndex == 9) return("RSI");
   if(patternIndex == 10) return("BB+SMA");
   if(patternIndex == 11) return("BB+SMA+H4");
   if(patternIndex == 12) return("Toque Ref");
   return("Padrao");
}

string _PatternScoreLine(int patternIndex, int wins, int losses, int draws, int signals)
{
   string line = _PatternScoreLabel(patternIndex) + ": " + IntegerToString(wins) + "x" + IntegerToString(losses) + " " + _HitRateText(wins, losses);
   if(draws > 0)
      line += " d:" + IntegerToString(draws);
   if(signals > (wins + losses + draws))
      line += " s:" + IntegerToString(signals);
   return(line);
}

void _ApplyResultToPatternScores(string pattern, string resultValue)
{
   int patternIndex = _PatternScoreIndex(pattern);
   if(patternIndex < 0 || patternIndex >= BB_PATTERN_SCORE_COUNT) return;

   string resultNorm = _ToLower(StringTrimLeft(StringTrimRight(resultValue)));
   if(resultNorm != "win" && resultNorm != "loss" && resultNorm != "draw") return;

   g_patternSignals[patternIndex]++;
   if(resultNorm == "win") g_patternWins[patternIndex]++;
   else if(resultNorm == "loss") g_patternLosses[patternIndex]++;
   else g_patternDraws[patternIndex]++;
}

void _ApplyResultToLocalScores(string resultValue, string pattern)
{
   string resultNorm = _ToLower(StringTrimLeft(StringTrimRight(resultValue)));
   if(resultNorm != "win" && resultNorm != "loss" && resultNorm != "draw") return;
   g_scoreSignals++;
   if(resultNorm == "win") g_scoreWins++;
   else if(resultNorm == "loss") g_scoreLosses++;
   else g_scoreDraws++;
   _ApplyResultToPatternScores(pattern, resultValue);
}

string _ScoreLine1(int wins, int losses)
{
   return("Wins: " + IntegerToString(wins) + "   Losses: " + IntegerToString(losses));
}

string _ScoreLine2(int draws, int signals)
{
   return("Draws: " + IntegerToString(draws) + "   Sinais: " + IntegerToString(signals));
}

string _GlobalScoreLine2(int wins, int losses, int draws, int signals)
{
   return("Draws: " + IntegerToString(draws) +
          "   Hit: " + _HitRateText(wins, losses) +
          "   Sinais: " + IntegerToString(signals));
}

string _HitRateText(int wins, int losses)
{
   int decided = wins + losses;
   if(decided <= 0) return("0.0%");
   double rate = (100.0 * wins) / decided;
   return(DoubleToString(rate, 1) + "%");
}

string _ChartScorePrefix()
{
   return("BB_SCORE_" + IntegerToString((int)ChartID()));
}

string _ChartScoreKey(string suffix)
{
   return(_ChartScorePrefix() + "_" + suffix);
}

void _BroadcastScoreboardRefresh()
{
   long chartId = ChartFirst();
   while(chartId >= 0)
   {
      EventChartCustom(chartId, BB_EVENT_FORCE_SCORE_REFRESH, 0, 0.0, "BB_FORCE_SCORE_REFRESH");
      chartId = ChartNext(chartId);
   }
}

void _BroadcastConfigRefresh()
{
   long chartId = ChartFirst();
   while(chartId >= 0)
   {
      EventChartCustom(chartId, BB_EVENT_FORCE_CONFIG_REFRESH, 0, 0.0, "BB_FORCE_CONFIG_REFRESH");
      chartId = ChartNext(chartId);
   }
}

void _SyncGlobalScoreboard()
{
   GlobalVariableSet(_ChartScoreKey("ACTIVE"), TimeCurrent() > 0 ? double(TimeCurrent()) : double(GetTickCount()));
   GlobalVariableSet(_ChartScoreKey("W"), g_scoreWins);
   GlobalVariableSet(_ChartScoreKey("L"), g_scoreLosses);
   GlobalVariableSet(_ChartScoreKey("D"), g_scoreDraws);
   GlobalVariableSet(_ChartScoreKey("S"), g_scoreSignals);
   for(int i = 0; i < BB_PATTERN_SCORE_COUNT; i++)
   {
      GlobalVariableSet(_ChartScoreKey("PW_" + IntegerToString(i)), g_patternWins[i]);
      GlobalVariableSet(_ChartScoreKey("PL_" + IntegerToString(i)), g_patternLosses[i]);
      GlobalVariableSet(_ChartScoreKey("PD_" + IntegerToString(i)), g_patternDraws[i]);
      GlobalVariableSet(_ChartScoreKey("PS_" + IntegerToString(i)), g_patternSignals[i]);
   }
}

void _DeleteGlobalScoreboard()
{
   GlobalVariableDel(_ChartScoreKey("ACTIVE"));
   GlobalVariableDel(_ChartScoreKey("W"));
   GlobalVariableDel(_ChartScoreKey("L"));
   GlobalVariableDel(_ChartScoreKey("D"));
   GlobalVariableDel(_ChartScoreKey("S"));
   for(int i = 0; i < BB_PATTERN_SCORE_COUNT; i++)
   {
      GlobalVariableDel(_ChartScoreKey("PW_" + IntegerToString(i)));
      GlobalVariableDel(_ChartScoreKey("PL_" + IntegerToString(i)));
      GlobalVariableDel(_ChartScoreKey("PD_" + IntegerToString(i)));
      GlobalVariableDel(_ChartScoreKey("PS_" + IntegerToString(i)));
   }
}

void _GetGlobalScores(int &wins, int &losses, int &draws, int &signals)
{
   wins = 0;
   losses = 0;
   draws = 0;
   signals = 0;
   int total = GlobalVariablesTotal();
   datetime nowTs = TimeCurrent();
   double nowFallback = double(GetTickCount());
   for(int i = 0; i < total; i++)
   {
      string name = GlobalVariableName(i);
      if(StringFind(name, "BB_SCORE_") != 0) continue;
      if(StringFind(name, "_ACTIVE") < 0) continue;
      double activeAt = GlobalVariableGet(name);
      if((nowTs > 0 && activeAt > 0.0 && (double)nowTs - activeAt > 180.0) ||
         (nowTs <= 0 && nowFallback - activeAt > 180000.0))
         continue;
      string prefix = StringSubstr(name, 0, StringLen(name) - StringLen("_ACTIVE"));
      wins += (int)GlobalVariableGet(prefix + "_W");
      losses += (int)GlobalVariableGet(prefix + "_L");
      draws += (int)GlobalVariableGet(prefix + "_D");
      signals += (int)GlobalVariableGet(prefix + "_S");
   }
}

void _GetGlobalPatternScores(int &wins[], int &losses[], int &draws[], int &signals[])
{
   ArrayInitialize(wins, 0);
   ArrayInitialize(losses, 0);
   ArrayInitialize(draws, 0);
   ArrayInitialize(signals, 0);

   int total = GlobalVariablesTotal();
   datetime nowTs = TimeCurrent();
   double nowFallback = double(GetTickCount());
   for(int i = 0; i < total; i++)
   {
      string name = GlobalVariableName(i);
      if(StringFind(name, "BB_SCORE_") != 0) continue;
      if(StringFind(name, "_ACTIVE") < 0) continue;
      double activeAt = GlobalVariableGet(name);
      if((nowTs > 0 && activeAt > 0.0 && (double)nowTs - activeAt > 180.0) ||
         (nowTs <= 0 && nowFallback - activeAt > 180000.0))
         continue;

      string prefix = StringSubstr(name, 0, StringLen(name) - StringLen("_ACTIVE"));
      for(int p = 0; p < BB_PATTERN_SCORE_COUNT; p++)
      {
         wins[p] += (int)GlobalVariableGet(prefix + "_PW_" + IntegerToString(p));
         losses[p] += (int)GlobalVariableGet(prefix + "_PL_" + IntegerToString(p));
         draws[p] += (int)GlobalVariableGet(prefix + "_PD_" + IntegerToString(p));
         signals[p] += (int)GlobalVariableGet(prefix + "_PS_" + IntegerToString(p));
      }
   }
}

void _DrawSignalArrow(string direction, datetime barTime, double anchorPrice)
{
   if(!InpDrawSignalArrows || barTime <= 0 || anchorPrice <= 0.0) return;

   string dir = _NormalizeDirection(direction);
   string name = "BB_SIG_" + IntegerToString((int)barTime) + "_" + dir;
   if(ObjectFind(0, name) < 0)
      ObjectCreate(0, name, OBJ_ARROW, 0, barTime, anchorPrice);

   double offset = MathMax(0, InpArrowOffsetPoints) * Point;
   double price = anchorPrice;
   int code = InpArrowCodeCall;
   color c = InpCallArrowColor;
   if(dir == "call")
      price = anchorPrice - offset;
   else
   {
      price = anchorPrice + offset;
      code = InpArrowCodePut;
      c = InpPutArrowColor;
   }

   ObjectMove(0, name, 0, barTime, price);
   ObjectSetInteger(0, name, OBJPROP_ARROWCODE, code);
   ObjectSetInteger(0, name, OBJPROP_COLOR, c);
   ObjectSetInteger(0, name, OBJPROP_WIDTH, 1);
   ObjectSetInteger(0, name, OBJPROP_HIDDEN, false);
   ObjectSetInteger(0, name, OBJPROP_SELECTABLE, false);
   ObjectSetInteger(0, name, OBJPROP_SELECTED, false);
}

bool _PatternUsesExactH4Line(string pattern)
{
   return(_ToLower(StringTrimLeft(StringTrimRight(pattern))) == "h4_touch_only");
}

void _DrawSignalArrowForPattern(string direction, string pattern, datetime barTime, double anchorPrice)
{
   if(!InpDrawSignalArrows || barTime <= 0 || anchorPrice <= 0.0) return;

   string dir = _NormalizeDirection(direction);
   string name = "BB_SIG_" + IntegerToString((int)barTime) + "_" + dir;
   if(ObjectFind(0, name) < 0)
      ObjectCreate(0, name, OBJ_ARROW, 0, barTime, anchorPrice);

   double offset = (_PatternUsesExactH4Line(pattern) ? 0.0 : MathMax(0, InpArrowOffsetPoints) * Point);
   double price = anchorPrice;
   int code = InpArrowCodeCall;
   color c = InpCallArrowColor;
   if(dir == "call")
      price = anchorPrice - offset;
   else
   {
      price = anchorPrice + offset;
      code = InpArrowCodePut;
      c = InpPutArrowColor;
   }

   ObjectMove(0, name, 0, barTime, price);
   ObjectSetInteger(0, name, OBJPROP_ARROWCODE, code);
   ObjectSetInteger(0, name, OBJPROP_COLOR, c);
   ObjectSetInteger(0, name, OBJPROP_WIDTH, 1);
   ObjectSetInteger(0, name, OBJPROP_HIDDEN, false);
   ObjectSetInteger(0, name, OBJPROP_SELECTABLE, false);
   ObjectSetInteger(0, name, OBJPROP_SELECTED, false);
}

void _DrawPatternLabel(string direction, string pattern, datetime barTime, double anchorPrice)
{
   if(!InpDrawPatternLabels || barTime <= 0 || anchorPrice <= 0.0) return;

   string dir = _NormalizeDirection(direction);
   string pat = _PatternShortLabel(pattern);
   string name = "BB_PAT_" + IntegerToString((int)barTime) + "_" + dir;
   if(ObjectFind(0, name) < 0)
      ObjectCreate(0, name, OBJ_TEXT, 0, barTime, anchorPrice);

   double offset = MathMax(0, InpPatternLabelOffsetPoints) * Point;
   double price = (dir == "call" ? anchorPrice - offset : anchorPrice + offset);
   color c = _PatternColor(pattern, dir);

   ObjectMove(0, name, 0, barTime, price);
   ObjectSetText(name, pat, 8, "Arial", c);
   ObjectSetInteger(0, name, OBJPROP_HIDDEN, false);
   ObjectSetInteger(0, name, OBJPROP_SELECTABLE, false);
   ObjectSetInteger(0, name, OBJPROP_SELECTED, false);
}

void _DrawPatternLabelForPattern(string direction, string pattern, datetime barTime, double anchorPrice)
{
   if(!InpDrawPatternLabels || barTime <= 0 || anchorPrice <= 0.0) return;

   string dir = _NormalizeDirection(direction);
   string pat = _PatternShortLabel(pattern);
   string name = "BB_PAT_" + IntegerToString((int)barTime) + "_" + dir;
   if(ObjectFind(0, name) < 0)
      ObjectCreate(0, name, OBJ_TEXT, 0, barTime, anchorPrice);

   double offset = (_PatternUsesExactH4Line(pattern) ? 0.0 : MathMax(0, InpPatternLabelOffsetPoints) * Point);
   double price = (dir == "call" ? anchorPrice - offset : anchorPrice + offset);
   color c = _PatternColor(pattern, dir);

   ObjectMove(0, name, 0, barTime, price);
   ObjectSetText(name, pat, 8, "Arial", c);
   ObjectSetInteger(0, name, OBJPROP_HIDDEN, false);
   ObjectSetInteger(0, name, OBJPROP_SELECTABLE, false);
   ObjectSetInteger(0, name, OBJPROP_SELECTED, false);
}

void _DrawPatternStageLabel(string prefix, string direction, string text, datetime barTime, double anchorPrice, color textColor, int extraOffsetPoints)
{
   if(!InpDrawPatternLabels || barTime <= 0 || anchorPrice <= 0.0 || StringLen(text) <= 0) return;

   string dir = _NormalizeDirection(direction);
   string name = prefix + IntegerToString((int)barTime) + "_" + dir;
   if(ObjectFind(0, name) < 0)
      ObjectCreate(0, name, OBJ_TEXT, 0, barTime, anchorPrice);

   double offset = MathMax(0, InpPatternLabelOffsetPoints + extraOffsetPoints) * Point;
   double price = (dir == "call" ? anchorPrice - offset : anchorPrice + offset);
   ObjectMove(0, name, 0, barTime, price);
   ObjectSetText(name, text, 8, "Arial", textColor);
   ObjectSetInteger(0, name, OBJPROP_HIDDEN, false);
   ObjectSetInteger(0, name, OBJPROP_SELECTABLE, false);
   ObjectSetInteger(0, name, OBJPROP_SELECTED, false);
}

void _DrawNextCandleColorConfirmationLabel(string direction, datetime barTime, double anchorPrice)
{
   _DrawPatternStageLabel("BB_PAT_CONFIRM_", direction, "CONFIRMACAO", barTime, anchorPrice, clrGold, 12);
}

void _DrawNextCandleColorFlow(string direction,
                              string pattern,
                              datetime patternBarTime,
                              double patternAnchorPrice,
                              datetime confirmationBarTime,
                              double confirmationAnchorPrice,
                              datetime entryBarTime,
                              double entryAnchorPrice)
{
   _DrawPatternStageLabel("BB_PAT_PATTERN_", direction, _PatternShortLabel(pattern), patternBarTime, patternAnchorPrice, _PatternColor(pattern, direction), 0);
   _DrawNextCandleColorConfirmationLabel(direction, confirmationBarTime, confirmationAnchorPrice);
   _DrawSignalArrowForPattern(direction, pattern, entryBarTime, entryAnchorPrice);
}

void _DrawTouchMarker(bool isLowerBand, datetime barTime, double anchorPrice)
{
   if(!InpDrawTouchMarkers || barTime <= 0 || anchorPrice <= 0.0) return;

   string name = "BB_TOUCH_" + IntegerToString((int)barTime) + (isLowerBand ? "_LOWER" : "_UPPER");
   if(ObjectFind(0, name) < 0)
      ObjectCreate(0, name, OBJ_ARROW, 0, barTime, anchorPrice);

   double offset = MathMax(0, InpTouchMarkerOffsetPoints) * Point;
   double price = (isLowerBand ? anchorPrice - offset : anchorPrice + offset);
   ObjectMove(0, name, 0, barTime, price);
   ObjectSetInteger(0, name, OBJPROP_ARROWCODE, (isLowerBand ? InpTouchMarkerCodeLower : InpTouchMarkerCodeUpper));
   ObjectSetInteger(0, name, OBJPROP_COLOR, (isLowerBand ? InpTouchLowerColor : InpTouchUpperColor));
   ObjectSetInteger(0, name, OBJPROP_WIDTH, 1);
   ObjectSetInteger(0, name, OBJPROP_HIDDEN, false);
   ObjectSetInteger(0, name, OBJPROP_SELECTABLE, false);
   ObjectSetInteger(0, name, OBJPROP_SELECTED, false);
}

void _DrawTouchMarkerForPattern(bool isLowerBand, string pattern, datetime barTime, double anchorPrice)
{
   if(!InpDrawTouchMarkers || barTime <= 0 || anchorPrice <= 0.0) return;

   string name = "BB_TOUCH_" + IntegerToString((int)barTime) + (isLowerBand ? "_LOWER" : "_UPPER");
   if(ObjectFind(0, name) < 0)
      ObjectCreate(0, name, OBJ_ARROW, 0, barTime, anchorPrice);

   double offset = (_PatternUsesExactH4Line(pattern) ? 0.0 : MathMax(0, InpTouchMarkerOffsetPoints) * Point);
   double price = (isLowerBand ? anchorPrice - offset : anchorPrice + offset);
   ObjectMove(0, name, 0, barTime, price);
   ObjectSetInteger(0, name, OBJPROP_ARROWCODE, (isLowerBand ? InpTouchMarkerCodeLower : InpTouchMarkerCodeUpper));
   ObjectSetInteger(0, name, OBJPROP_COLOR, (isLowerBand ? InpTouchLowerColor : InpTouchUpperColor));
   ObjectSetInteger(0, name, OBJPROP_WIDTH, 1);
   ObjectSetInteger(0, name, OBJPROP_HIDDEN, false);
   ObjectSetInteger(0, name, OBJPROP_SELECTABLE, false);
   ObjectSetInteger(0, name, OBJPROP_SELECTED, false);
}

string _PatternShortLabel(string pattern)
{
   string p = _ToLower(StringTrimLeft(StringTrimRight(pattern)));
   if(p == "h4_wick_sma100") return("H4+SMA100");
   if(p == "bb_sma_h4") return("BB+SMA+H4");
   if(p == "bb_sma") return("BB+SMA");
   if(p == "h4_touch_only") return("TOQUE " + _ReferenceTimeframeLabel());
   if(p == "rsi") return("RSI");
   if(p == "bullish_engulfing") return("ENGOLFO ALTA");
   if(p == "bearish_engulfing") return("ENGOLFO BAIXA");
   if(p == "hammer") return("MARTELO");
   if(p == "shooting_star") return("ESTRELA CADENTE");
   if(p == "doji") return("DOJI");
   if(p == "piercing_line") return("LINHA DE PERFURACAO");
   if(p == "dark_cloud_cover") return("NUVEM NEGRA");
   if(p == "morning_star") return("ESTRELA DA MANHA");
   if(p == "evening_star") return("ESTRELA DA NOITE");
   return(p);
}

color _PatternColor(string pattern, string direction)
{
   string p = _ToLower(StringTrimLeft(StringTrimRight(pattern)));
   if(p == "rsi") return(clrWhite);
   if(p == "hammer") return(clrLimeGreen);
   if(p == "shooting_star") return(clrOrangeRed);
   if(p == "bullish_engulfing") return(clrDeepSkyBlue);
   if(p == "bearish_engulfing") return(clrMagenta);
   if(p == "doji") return(clrGold);
   if(p == "piercing_line") return(clrTurquoise);
   if(p == "dark_cloud_cover") return(clrIndianRed);
   if(p == "morning_star") return(clrSpringGreen);
   if(p == "evening_star") return(clrSalmon);
   return(_NormalizeDirection(direction) == "call" ? InpCallArrowColor : InpPutArrowColor);
}

bool _HandleSkipCycleCandidate(string direction, string pattern, double bandPrice, datetime touchBarTime)
{
   if(!g_skipUntilLossEnabled) return(false);
   if(_SharedSkipCyclePendingActive())
   {
      if(InpEnableLog)
         Print("Skip loss: sinal ignorado durante avaliacao pendente. sym=", _Symbol, " dir=", direction, " pattern=", pattern);
      return(true);
   }

   string dir = _NormalizeDirection(direction);
   string tf = _GetTimeframeString();
   string fonte = _ResolveSignalFonte("");
   datetime signalTs = TimeCurrent();
   string levelId = "bb_" + pattern;
   string signalKey = _BuildSignalKey(_Symbol, dir, tf, signalTs, levelId, -1, bandPrice);
   double entryPrice = _EntryPriceForDirection(dir);
   if(entryPrice <= 0.0) return(false);

   int state = _GetSkipCycleState();
   bool sendNow = (state == BB_SKIP_SEND_NEXT);
   if(sendNow)
   {
      _TriggerSignal(direction, pattern, bandPrice, touchBarTime);
      if(!g_pendingActive) return(false);
      _StartSkipCyclePending(true, g_pendingIsCall, g_pendingEntryPrice, g_pendingEntryBarTime, g_pendingSignalTs, g_pendingSignalKey, g_pendingSignalTf, g_pendingFonte, g_pendingPattern);
      if(InpEnableLog)
         Print("Skip loss: sinal real liberado. sym=", _Symbol, " dir=", dir, " pattern=", pattern);
      return(true);
   }

   _StartSkipCyclePending(false, (dir == "call"), entryPrice, Time[0], signalTs, signalKey, tf, fonte, pattern);
   if(InpEnableLog)
      Print("Skip loss: sinal virtual ignorado aguardando LOSS. sym=", _Symbol, " dir=", dir, " pattern=", pattern);
   return(true);
}

void _ClearNextCandleColorPending()
{
   g_nextCandleColorPendingActive = false;
   g_nextCandleColorPendingIsCall = false;
   g_nextCandleColorPendingBandPrice = 0.0;
   g_nextCandleColorPendingTouchBarTime = 0;
   g_nextCandleColorPendingPattern = "";
   g_nextCandleColorPendingPatternBarTime = 0;
   g_nextCandleColorPendingPatternAnchorPrice = 0.0;
}

void _StartNextCandleColorPending(string direction,
                                  string pattern,
                                  double bandPrice,
                                  datetime touchBarTime,
                                  datetime patternBarTime,
                                  double patternAnchorPrice)
{
   g_nextCandleColorPendingActive = true;
   g_nextCandleColorPendingIsCall = (_NormalizeDirection(direction) == "call");
   g_nextCandleColorPendingBandPrice = bandPrice;
   g_nextCandleColorPendingTouchBarTime = touchBarTime;
   g_nextCandleColorPendingPattern = pattern;
   g_nextCandleColorPendingPatternBarTime = patternBarTime;
   g_nextCandleColorPendingPatternAnchorPrice = patternAnchorPrice;
   if(InpEnableLog)
      Print("Filtro cor proxima vela: aguardando confirmacao. sym=", _Symbol,
            " dir=", (g_nextCandleColorPendingIsCall ? "call" : "put"),
            " pattern=", pattern);
   _RefreshChartUi();
}

bool _IsCandleColorFavorable(bool isCall, int shift)
{
   if(shift < 0 || shift >= Bars) return(false);
   if(isCall)
      return(Close[shift] > Open[shift]);
   return(Close[shift] < Open[shift]);
}

string _NextCandleColorConfirmStatusText()
{
   if(!g_nextCandleColorConfirmEnabled)
      return("Filtro desligado");
   if(g_nextCandleColorPendingActive)
   {
      string candleColor = (g_nextCandleColorPendingIsCall ? "verde" : "vermelha");
      return("Aguardando fechamento " + candleColor + " | " +
             (g_nextCandleColorPendingIsCall ? "CALL" : "PUT") +
             " " + _PatternShortLabel(g_nextCandleColorPendingPattern));
   }
   return("Confirma sinal so se a proxima vela fechar a favor");
}

bool _ProcessNextCandleColorPending()
{
   if(!g_nextCandleColorPendingActive) return(false);
   int shift = 1;
   if(shift >= Bars) return(false);

   bool isCall = g_nextCandleColorPendingIsCall;
   string direction = (isCall ? "call" : "put");
   string pattern = g_nextCandleColorPendingPattern;
   double bandPrice = g_nextCandleColorPendingBandPrice;
   datetime touchBarTime = g_nextCandleColorPendingTouchBarTime;
   bool confirmed = _IsCandleColorFavorable(isCall, shift);

   _ClearNextCandleColorPending();
   _RefreshChartUi();

   if(!confirmed)
   {
      if(InpEnableLog)
         Print("Filtro cor proxima vela: sinal descartado. sym=", _Symbol,
               " dir=", direction,
               " pattern=", pattern,
               " candle_open=", DoubleToString(Open[shift], Digits),
               " candle_close=", DoubleToString(Close[shift], Digits));
      return(false);
   }

   if(InpEnableLog)
      Print("Filtro cor proxima vela: confirmacao aprovada. sym=", _Symbol,
            " dir=", direction,
            " pattern=", pattern);

   _DrawNextCandleColorFlow(
      direction,
      pattern,
      g_nextCandleColorPendingPatternBarTime,
      g_nextCandleColorPendingPatternAnchorPrice,
      Time[shift],
      (isCall ? Low[shift] : High[shift]),
      Time[0],
      (isCall ? Low[0] : High[0])
   );

   if(g_skipUntilLossEnabled)
   {
      if(_HandleSkipCycleCandidate(direction, pattern, bandPrice, touchBarTime))
         return(true);
   }
   if(_ConsumeBlockedSignal(direction, pattern))
      return(true);

   return(_TriggerSignalAdvanced(direction,
                                 pattern,
                                 bandPrice,
                                 touchBarTime,
                                 Time[0],
                                 (isCall ? Low[0] : High[0]),
                                 Time[0],
                                 true,
                                 false));
}

bool _TriggerSignalAdvanced(string direction,
                            string pattern,
                            double bandPrice,
                            datetime touchBarTime,
                            datetime signalBarTime,
                            double signalAnchorPrice,
                            datetime pendingEntryBarTime,
                            bool pendingUseEntryBarOpen,
                            bool drawDefaultVisuals)
{
   string tf = _GetTimeframeString();
   string dir = _NormalizeDirection(direction);
   string fonte = _ResolveSignalFonte("");
   datetime signalTs = TimeCurrent();
   string levelId = "bb_" + pattern;
   string signalKey = _BuildSignalKey(_Symbol, dir, tf, signalTs, levelId, -1, bandPrice);
   bool ok = _SendCloudExecuteSignal(_Symbol, dir, tf, bandPrice, levelId, signalTs, signalKey, pattern, touchBarTime);
   if(!ok) return(false);
   if(InpEnableScalperMode)
      _TryOpenScalperTrade(dir, signalKey, pattern);

   if(drawDefaultVisuals)
   {
      _DrawSignalArrowForPattern(dir, pattern, signalBarTime, signalAnchorPrice);
      _DrawPatternLabelForPattern(dir, pattern, signalBarTime, signalAnchorPrice);
   }

   g_pendingActive = true;
   g_pendingIsCall = (dir == "call");
   g_pendingEntryPrice = _EntryPriceForDirection(dir);
   g_pendingEntryBarTime = pendingEntryBarTime;
   g_pendingSignalTs = signalTs;
   g_pendingSignalKey = signalKey;
   g_pendingSignalTf = tf;
   g_pendingFonte = fonte;
   g_pendingPattern = pattern;
   g_pendingUseEntryBarOpen = pendingUseEntryBarOpen;
   g_lastTriggeredSignalBarTime = signalBarTime;

   if(InpEnableLog)
      Print("Virtual pending iniciado: ", _Symbol, " ", dir,
            " entry_bar=", TimeToString(pendingEntryBarTime, TIME_DATE|TIME_MINUTES),
            " pattern=", pattern,
            " preclose=", (pendingUseEntryBarOpen ? "true" : "false"));
   return(true);
}

bool _TryPreCloseSignal()
{
   return(false);
}

void _ProcessSkipCyclePending()
{
   if(!g_skipPendingActive) return;

   int shift = iBarShift(_Symbol, _Period, g_skipPendingEntryBarTime, true);
   if(shift < 0 || shift == 0) return;

   double closePrice = iClose(_Symbol, _Period, shift);
   if(closePrice <= 0.0) return;

   double tol = MathMax(0, InpResultTolerancePoints) * Point;
   double diff = (g_skipPendingIsCall ? (closePrice - g_skipPendingEntryPrice) : (g_skipPendingEntryPrice - closePrice));
   string resultValue = "draw";
   if(diff > tol) resultValue = "win";
   else if(diff < -tol) resultValue = "loss";

   _SendCloudSignalResult(_Symbol,
      (g_skipPendingIsCall ? "call" : "put"),
      g_skipPendingSignalTf,
      g_skipPendingSignalTs,
      g_skipPendingSignalKey,
      resultValue,
      diff / Point,
      closePrice,
      TimeCurrent(),
      g_skipPendingFonte);

   _SetSkipCycleState(_SkipCycleNextStateFromResult(resultValue));
   g_skipLastResult = _ToUpper(resultValue);
   g_skipLastSymbol = _Symbol;
   g_skipLastSent = g_skipPendingSent;
   if(InpEnableLog)
      Print("Skip loss: avaliacao fechada. sym=", _Symbol,
            " dir=", (g_skipPendingIsCall ? "call" : "put"),
            " result=", resultValue,
            " pattern=", g_skipPendingPattern,
            " modo=", (g_skipPendingSent ? "real" : "virtual"),
            " next_state=", _SkipCycleStateLabel(_GetSkipCycleState()));

   _ClearLocalSkipCyclePending();
   _ClearSharedSkipCyclePending();
   _RefreshChartUi();
   _BroadcastConfigRefresh();
}

void _OnNewClosedBar()
{
   int shift = 1;
   if(g_lastTriggeredSignalBarTime == Time[shift])
      return;
   if(g_pendingActive) return;
   if(g_skipUntilLossEnabled && _SharedSkipCyclePendingActive()) return;
   datetime refH4BarTime = 0;
   double refHigh = 0.0;
   double refLow = 0.0;
   if(!_LoadReferenceH4Levels(Time[shift], refH4BarTime, refHigh, refLow))
      return;

   g_referenceH4BarTime = refH4BarTime;
   g_referenceH4High = refHigh;
   g_referenceH4Low = refLow;

   string direction = "";
   string pattern = "";
   double triggerPrice = 0.0;
   double markerPrice = 0.0;
   if(g_h4TouchOnlyModeEnabled)
   {
      if(!_ResolveH4TouchOnlySignal(shift, refHigh, refLow, direction, triggerPrice, markerPrice))
         return;
      if(!_RegisterH4TouchOnlyCycle(direction, refH4BarTime))
         return;
      pattern = "h4_touch_only";
      _DrawTouchMarkerForPattern((direction == "call"), pattern, Time[shift], markerPrice);
   }
   else
   {
      double smaValue = _SetupSmaValue(shift);
      if(smaValue <= 0.0) return;
      if(!_TouchesSetupSma(shift, smaValue))
         return;

      int trendState = _GetTrendState(shift);
      if(trendState == 0)
         return;

      direction = (trendState > 0 ? "call" : "put");
      if(!_TrendAllowsDirection(direction, shift))
         return;
      if(!_H4ConfluencePasses(direction, shift, refHigh, refLow))
         return;

      pattern = (g_h4ConfluenceEnabled ? "bb_sma_h4" : "bb_sma");
      triggerPrice = smaValue;
      if(g_h4ConfluenceEnabled)
         _DrawTouchMarker((direction == "call"), Time[shift], (direction == "call" ? Low[shift] : High[shift]));
   }

   if(direction == "call")
   {
      if(g_skipUntilLossEnabled)
      {
         if(_HandleSkipCycleCandidate("call", pattern, triggerPrice, Time[shift]))
            return;
      }
      if(_ConsumeBlockedSignal("call", pattern)) return;
      _TriggerSignal("call", pattern, triggerPrice, Time[shift]);
      return;
   }

   if(g_skipUntilLossEnabled)
   {
      if(_HandleSkipCycleCandidate("put", pattern, triggerPrice, Time[shift]))
         return;
   }
   if(_ConsumeBlockedSignal("put", pattern)) return;
   _TriggerSignal("put", pattern, triggerPrice, Time[shift]);
}

void _AgeTouchWindows()
{
   if(g_lowerTouchActive)
   {
      g_lowerTouchBarsLeft--;
      if(g_lowerTouchBarsLeft <= 0)
      {
         g_lowerTouchActive = false;
         g_lowerTouchBandPrice = 0.0;
         g_lowerTouchBarTime = 0;
      }
   }

   if(g_upperTouchActive)
   {
      g_upperTouchBarsLeft--;
      if(g_upperTouchBarsLeft <= 0)
      {
         g_upperTouchActive = false;
         g_upperTouchBandPrice = 0.0;
         g_upperTouchBarTime = 0;
      }
   }
}

bool _TouchesLowerBand(int shift, double lowerBand)
{
   double nearTol = MathMax(0, g_bandNearToleranceCurrent) * Point;
   double penetration = MathMax(0, g_bandMinPenetrationCurrent) * Point;
   double low = Low[shift];
   double close = Close[shift];
   if(low > (lowerBand + nearTol)) return(false);
   if(penetration > 0.0 && low > (lowerBand - penetration)) return(false);
   if(InpRequireCloseInsideBand && close < lowerBand) return(false);
   return(true);
}

bool _TouchesUpperBand(int shift, double upperBand)
{
   double nearTol = MathMax(0, g_bandNearToleranceCurrent) * Point;
   double penetration = MathMax(0, g_bandMinPenetrationCurrent) * Point;
   double high = High[shift];
   double close = Close[shift];
   if(high < (upperBand - nearTol)) return(false);
   if(penetration > 0.0 && high < (upperBand + penetration)) return(false);
   if(InpRequireCloseInsideBand && close > upperBand) return(false);
   return(true);
}

void _BackfillHistoricalVisuals()
{
   int maxShift = MathMin(Bars - 2, _VisualHistoryBars());
   if(maxShift < 3) return;

   _ResetLocalScores();
   _ResetH4BreakStates();
   int histConsecutiveLosses = 0;
   int histBlockRemainingSignals = 0;
   int histSkipCycleState = BB_SKIP_WAIT_LOSS;
   datetime histLastCallRefBarTime = 0;
   datetime histLastPutRefBarTime = 0;

   for(int shift = maxShift; shift >= 1; shift--)
   {
      datetime refH4BarTime = 0;
      double refHigh = 0.0;
      double refLow = 0.0;
      if(!_LoadReferenceH4Levels(Time[shift], refH4BarTime, refHigh, refLow))
         continue;

      string histDirection = "";
      string pattern = "";
      double histBandPrice = 0.0;
      double markerPrice = 0.0;
      if(g_h4TouchOnlyModeEnabled)
      {
         if(!_ResolveH4TouchOnlySignal(shift, refHigh, refLow, histDirection, histBandPrice, markerPrice))
            continue;
         if(histDirection == "call")
         {
            if(histLastCallRefBarTime == refH4BarTime)
               continue;
            histLastCallRefBarTime = refH4BarTime;
         }
         else if(histDirection == "put")
         {
            if(histLastPutRefBarTime == refH4BarTime)
               continue;
            histLastPutRefBarTime = refH4BarTime;
         }
         else
            continue;
         pattern = "h4_touch_only";
         _DrawTouchMarkerForPattern((histDirection == "call"), pattern, Time[shift], markerPrice);
      }
      else
      {
         double smaValue = _SetupSmaValue(shift);
         if(smaValue <= 0.0) continue;

         if(!_TouchesSetupSma(shift, smaValue))
            continue;

         int trendState = _GetTrendState(shift);
         if(trendState == 0)
            continue;

         histDirection = (trendState > 0 ? "call" : "put");
         if(!_H4ConfluencePasses(histDirection, shift, refHigh, refLow))
            continue;

         pattern = (g_h4ConfluenceEnabled ? "bb_sma_h4" : "bb_sma");
         histBandPrice = smaValue;
         if(g_h4ConfluenceEnabled)
            _DrawTouchMarker((histDirection == "call"), Time[shift], (histDirection == "call" ? Low[shift] : High[shift]));
      }

      string histResult = "";
      if(!_ResolveHistoricalSignalResult(histDirection, shift, histResult))
         continue;

      if(g_skipUntilLossEnabled)
      {
         if(histSkipCycleState == BB_SKIP_SEND_NEXT)
         {
            _DrawHistoricalSignal(histDirection, pattern, shift, histBandPrice, refH4BarTime);
            _ApplyResultToLocalScores(histResult, pattern);
         }
         histSkipCycleState = _SkipCycleNextStateFromResult(histResult);
      }
      else if(histBlockRemainingSignals > 0)
         histBlockRemainingSignals--;
      else
      {
         _DrawHistoricalSignal(histDirection, pattern, shift, histBandPrice, refH4BarTime);
         _UpdateHistoricalLossBlockState(histDirection, shift, histConsecutiveLosses, histBlockRemainingSignals);
         _ApplyResultToLocalScores(histResult, pattern);
      }
   }
}

void _DrawHistoricalSignal(string direction, string pattern, int shift, double bandPrice, datetime touchBarTime)
{
   string dir = _NormalizeDirection(direction);
   if(dir == "unknown" || shift < 1 || shift >= Bars) return;
   _DrawPatternLabelForPattern(dir, pattern, Time[shift], _SignalVisualAnchorPrice(dir, pattern, shift, bandPrice, false));
   if(shift >= 1)
      _DrawSignalArrowForPattern(dir, pattern, Time[shift - 1], _SignalVisualAnchorPrice(dir, pattern, shift - 1, bandPrice, true));
}

bool _UseCandlePatternMode()
{
   return(g_signalModeCurrent != BB_SIGNAL_TOUCH_RSI);
}

bool _UseTouchRsiOnlyMode()
{
   return(g_signalModeCurrent == BB_SIGNAL_TOUCH_RSI);
}

bool _UseRsiInCurrentMode()
{
   return(g_signalModeCurrent == BB_SIGNAL_TOUCH_RSI || g_signalModeCurrent == BB_SIGNAL_TOUCH_RSI_PATTERN);
}

bool _AllowsDirectionForMode(string direction, int shift)
{
   if(_UseRsiInCurrentMode())
      return(_RsiAllowsDirection(direction, shift));
   return(true);
}

double _SignalVisualAnchorPrice(string direction, string pattern, int shift, double bandPrice, bool entryBar)
{
   string dir = _NormalizeDirection(direction);
   string patt = _ToLower(StringTrimLeft(StringTrimRight(pattern)));
   if(patt == "h4_touch_only" && bandPrice > 0.0)
      return(bandPrice);

   int usedShift = shift;
   if(usedShift < 0) usedShift = 0;
   if(usedShift >= Bars) usedShift = Bars - 1;
   if(dir == "call")
      return(entryBar ? Open[usedShift] : Low[usedShift]);
   return(entryBar ? Open[usedShift] : High[usedShift]);
}

bool _ResolveH4TouchOnlySignal(int shift, double refHigh, double refLow, string &direction, double &triggerPrice, double &markerPrice)
{
   direction = "";
   triggerPrice = 0.0;
   markerPrice = 0.0;
   if(shift < 0 || shift >= Bars) return(false);

   double tol = MathMax(0, InpH4BreakTolerancePoints) * Point;
   bool touchLower = _IsH4TouchRejectionCall(shift, refLow, tol);
   bool touchUpper = _IsH4TouchRejectionPut(shift, refHigh, tol);
   if(touchLower == touchUpper)
      return(false);

   if(touchLower)
   {
      direction = "call";
      triggerPrice = refLow;
      markerPrice = refLow;
      return(true);
   }

   direction = "put";
   triggerPrice = refHigh;
   markerPrice = refHigh;
   return(true);
}

double _UpperBandValue(int shift)
{
   return(iBands(_Symbol, _Period, MathMax(2, InpBollingerPeriod), InpBollingerDeviation, InpBollingerShift, InpBollingerAppliedPrice, MODE_UPPER, shift));
}

double _LowerBandValue(int shift)
{
   return(iBands(_Symbol, _Period, MathMax(2, InpBollingerPeriod), InpBollingerDeviation, InpBollingerShift, InpBollingerAppliedPrice, MODE_LOWER, shift));
}

int _GetTrendState(int shift)
{
   if(shift < 0 || shift >= Bars) return(0);
   double smaNow = _SetupSmaValue(shift);
   double upperBand = _UpperBandValue(shift);
   double lowerBand = _LowerBandValue(shift);
   if(smaNow <= 0.0 || upperBand <= 0.0 || lowerBand <= 0.0) return(0);

   if(smaNow < lowerBand) return(1);
   if(smaNow > upperBand) return(-1);
   return(0);
}

bool _TrendAllowsDirection(string direction, int shift)
{
   int trendState = _GetTrendState(shift);
   if(trendState == 0) return(false);
   string dir = _NormalizeDirection(direction);
   if(dir == "call") return(trendState > 0);
   if(dir == "put") return(trendState < 0);
   return(false);
}

string _TrendName(int trendState)
{
   if(trendState > 0) return("alta");
   if(trendState < 0) return("baixa");
   return("sem tendencia");
}

string _TrendEntryScopeText(int trendState)
{
   if(trendState > 0) return("somente compra");
   if(trendState < 0) return("somente venda");
   return("sem entrada");
}

string _TrendStatusText(int shift)
{
   int trendState = _GetTrendState(shift);
   if(trendState > 0)
      return("Tendencia: alta | SMA100 abaixo da banda inferior");
   if(trendState < 0)
      return("Tendencia: baixa | SMA100 acima da banda superior");
   return("Tendencia: sem tendencia | Entradas: sem entrada");
}

bool _H4ConfluencePasses(string direction, int shift, double refHigh, double refLow)
{
   if(!g_h4ConfluenceEnabled) return(true);
   string dir = _NormalizeDirection(direction);
   double tol = MathMax(0, InpH4BreakTolerancePoints) * Point;
   if(dir == "call")
      return(Low[shift] <= (refLow + tol));
   if(dir == "put")
      return(High[shift] >= (refHigh - tol));
   return(false);
}

bool _ConsumeBlockedSignal(string direction, string pattern)
{
   if(!InpEnableLossStreakBlock) return(false);
   if(g_blockRemainingSignals <= 0) return(false);
   g_blockRemainingSignals--;
   if(InpEnableLog)
      Print("Sinal bloqueado por sequencia de losses: sym=", _Symbol, " dir=", direction, " pattern=", pattern,
            " restantes=", IntegerToString(g_blockRemainingSignals));
   g_lowerTouchActive = false;
   g_upperTouchActive = false;
   g_lowerTouchBarsLeft = 0;
   g_upperTouchBarsLeft = 0;
   return(true);
}

void _UpdateLossBlockState(string resultValue)
{
   if(!InpEnableLossStreakBlock) return;

   string resultNorm = _ToLower(StringTrimLeft(StringTrimRight(resultValue)));
   if(resultNorm == "loss")
   {
      g_consecutiveLosses++;
      if(g_consecutiveLosses >= MathMax(1, InpLossStreakThreshold))
      {
         g_blockRemainingSignals = MathMax(0, InpBlockNextSignalsCount);
         g_consecutiveLosses = 0;
         if(InpEnableLog)
            Print("Bloqueio ativado apos sequencia de losses: sym=", _Symbol, " bloquear_proximos=", IntegerToString(g_blockRemainingSignals));
      }
      return;
   }

   if(resultNorm == "win" || resultNorm == "draw")
      g_consecutiveLosses = 0;
}

bool _ResolveHistoricalSignalResult(string direction, int signalShift, string &resultValue)
{
   resultValue = "";
   int entryShift = signalShift - 1;
   if(entryShift <= 0 || entryShift >= Bars) return(false);

   double entryPrice = Open[entryShift];
   double closePrice = Close[entryShift];
   if(entryPrice <= 0.0 || closePrice <= 0.0) return(false);

   double tol = MathMax(0, InpResultTolerancePoints) * Point;
   bool isCall = (_NormalizeDirection(direction) == "call");
   double diff = (isCall ? (closePrice - entryPrice) : (entryPrice - closePrice));
   resultValue = "draw";
   if(diff > tol) resultValue = "win";
   else if(diff < -tol) resultValue = "loss";
   return(true);
}

void _UpdateHistoricalLossBlockState(string direction, int signalShift, int &consecutiveLosses, int &blockRemainingSignals)
{
   if(!InpEnableLossStreakBlock) return;

   string resultValue = "";
   if(!_ResolveHistoricalSignalResult(direction, signalShift, resultValue)) return;
   if(resultValue == "loss")
   {
      consecutiveLosses++;
      if(consecutiveLosses >= MathMax(1, InpLossStreakThreshold))
      {
         blockRemainingSignals = MathMax(0, InpBlockNextSignalsCount);
         consecutiveLosses = 0;
      }
      return;
   }

   if(resultValue == "win" || resultValue == "draw")
      consecutiveLosses = 0;
}

bool _RsiAllowsDirection(string direction, int shift)
{
   if(!InpUseRsiFilter) return(true);

   int period = MathMax(2, InpRsiPeriod);
   double rsi = iRSI(_Symbol, _Period, period, PRICE_CLOSE, shift);
   if(rsi <= 0.0 || rsi > 100.0) return(false);

   string dir = _NormalizeDirection(direction);
   if(dir == "call")
      return(rsi <= g_rsiOversoldCurrent);
   if(dir == "put")
      return(rsi >= g_rsiOverboughtCurrent);
   return(false);
}

bool _IsBullishReversalPattern(int shift, string &pattern)
{
   pattern = "";
   if(g_enableBullishEngulfing && _IsBullishEngulfing(shift))
   {
      pattern = "bullish_engulfing";
      return(true);
   }
   if(g_enablePiercingLine && _IsPiercingLine(shift))
   {
      pattern = "piercing_line";
      return(true);
   }
   if(g_enableMorningStar && _IsMorningStar(shift))
   {
      pattern = "morning_star";
      return(true);
   }
   if(g_enableHammer && _IsHammer(shift))
   {
      pattern = "hammer";
      return(true);
   }
   if(g_enableDoji && _IsDoji(shift))
   {
      pattern = "doji";
      return(true);
   }
   return(false);
}

bool _IsBearishReversalPattern(int shift, string &pattern)
{
   pattern = "";
   if(g_enableBearishEngulfing && _IsBearishEngulfing(shift))
   {
      pattern = "bearish_engulfing";
      return(true);
   }
   if(g_enableDarkCloudCover && _IsDarkCloudCover(shift))
   {
      pattern = "dark_cloud_cover";
      return(true);
   }
   if(g_enableEveningStar && _IsEveningStar(shift))
   {
      pattern = "evening_star";
      return(true);
   }
   if(g_enableShootingStar && _IsShootingStar(shift))
   {
      pattern = "shooting_star";
      return(true);
   }
   if(g_enableDoji && _IsDoji(shift))
   {
      pattern = "doji";
      return(true);
   }
   return(false);
}

bool _IsDoji(int shift)
{
   double bodyPts = _BodyPoints(shift);
   if(bodyPts > MathMax(0.0, InpDojiMaxBodyPoints)) return(false);
   double rangePts = (High[shift] - Low[shift]) / Point;
   if(rangePts <= bodyPts) return(false);
   return(true);
}

bool _IsBullishEngulfing(int shift)
{
   if(shift + 1 >= Bars) return(false);
   double o1 = Open[shift],  c1 = Close[shift];
   double o2 = Open[shift + 1], c2 = Close[shift + 1];
   if(c1 <= o1 || c2 >= o2) return(false);
   if(_BodyPoints(shift) < InpMinBodyPoints || _BodyPoints(shift + 1) < InpMinBodyPoints) return(false);
   return(o1 <= c2 && c1 >= o2);
}

bool _IsBearishEngulfing(int shift)
{
   if(shift + 1 >= Bars) return(false);
   double o1 = Open[shift],  c1 = Close[shift];
   double o2 = Open[shift + 1], c2 = Close[shift + 1];
   if(c1 >= o1 || c2 <= o2) return(false);
   if(_BodyPoints(shift) < InpMinBodyPoints || _BodyPoints(shift + 1) < InpMinBodyPoints) return(false);
   return(o1 >= c2 && c1 <= o2);
}

bool _IsHammer(int shift)
{
   double body = _BodySize(shift);
   if(body < InpMinBodyPoints * Point) return(false);
   double lower = _LowerWick(shift);
   double upper = _UpperWick(shift);
   return(lower >= body * InpHammerShadowBodyRatio && upper <= body * InpOppositeShadowMaxBodyRatio);
}

bool _IsShootingStar(int shift)
{
   double body = _BodySize(shift);
   if(body < InpMinBodyPoints * Point) return(false);
   double lower = _LowerWick(shift);
   double upper = _UpperWick(shift);
   return(upper >= body * InpHammerShadowBodyRatio && lower <= body * InpOppositeShadowMaxBodyRatio);
}

bool _IsPiercingLine(int shift)
{
   if(shift + 1 >= Bars) return(false);
   double o1 = Open[shift], c1 = Close[shift];
   double o2 = Open[shift + 1], c2 = Close[shift + 1];
   if(c1 <= o1 || c2 >= o2) return(false);
   if(_BodyPoints(shift) < InpMinBodyPoints || _BodyPoints(shift + 1) < InpMinBodyPoints) return(false);
   double midPrev = (o2 + c2) * 0.5;
   if(c1 <= midPrev) return(false);
   if(c1 >= o2) return(false);
   if(o1 > c2) return(false);
   return(true);
}

bool _IsDarkCloudCover(int shift)
{
   if(shift + 1 >= Bars) return(false);
   double o1 = Open[shift], c1 = Close[shift];
   double o2 = Open[shift + 1], c2 = Close[shift + 1];
   if(c1 >= o1 || c2 <= o2) return(false);
   if(_BodyPoints(shift) < InpMinBodyPoints || _BodyPoints(shift + 1) < InpMinBodyPoints) return(false);
   double midPrev = (o2 + c2) * 0.5;
   if(c1 >= midPrev) return(false);
   if(c1 <= o2) return(false);
   if(o1 < c2) return(false);
   return(true);
}

bool _IsMorningStar(int shift)
{
   if(shift + 2 >= Bars) return(false);
   double o0 = Open[shift], c0 = Close[shift];
   double o1 = Open[shift + 1], c1 = Close[shift + 1];
   double o2 = Open[shift + 2], c2 = Close[shift + 2];
   double body0 = _BodyPoints(shift);
   double body1 = _BodyPoints(shift + 1);
   double body2 = _BodyPoints(shift + 2);
   double smallBodyMax = MathMax(InpDojiMaxBodyPoints * 2.0, InpMinBodyPoints * 0.6);
   if(c0 <= o0 || c2 >= o2) return(false);
   if(body0 < InpMinBodyPoints || body2 < InpMinBodyPoints) return(false);
   if(body1 > smallBodyMax) return(false);
   if(MathMin(o1, c1) > c2) return(false);
   if(c0 <= ((o2 + c2) * 0.5)) return(false);
   return(true);
}

bool _IsEveningStar(int shift)
{
   if(shift + 2 >= Bars) return(false);
   double o0 = Open[shift], c0 = Close[shift];
   double o1 = Open[shift + 1], c1 = Close[shift + 1];
   double o2 = Open[shift + 2], c2 = Close[shift + 2];
   double body0 = _BodyPoints(shift);
   double body1 = _BodyPoints(shift + 1);
   double body2 = _BodyPoints(shift + 2);
   double smallBodyMax = MathMax(InpDojiMaxBodyPoints * 2.0, InpMinBodyPoints * 0.6);
   if(c0 >= o0 || c2 <= o2) return(false);
   if(body0 < InpMinBodyPoints || body2 < InpMinBodyPoints) return(false);
   if(body1 > smallBodyMax) return(false);
   if(MathMax(o1, c1) < c2) return(false);
   if(c0 >= ((o2 + c2) * 0.5)) return(false);
   return(true);
}

double _BodySize(int shift)
{
   return(MathAbs(Close[shift] - Open[shift]));
}

double _BodyPoints(int shift)
{
   return(_BodySize(shift) / Point);
}

double _UpperWick(int shift)
{
   double top = MathMax(Open[shift], Close[shift]);
   return(MathMax(0.0, High[shift] - top));
}

double _LowerWick(int shift)
{
   double bottom = MathMin(Open[shift], Close[shift]);
   return(MathMax(0.0, bottom - Low[shift]));
}

void _TriggerSignal(string direction, string pattern, double bandPrice, datetime touchBarTime)
{
   string dir = _NormalizeDirection(direction);
   if(_TriggerSignalAdvanced(direction,
                             pattern,
                             bandPrice,
                             touchBarTime,
                             Time[0],
                             Open[0],
                             Time[0],
                             false,
                             false))
   {
      _DrawPatternLabelForPattern(dir, pattern, Time[1], _SignalVisualAnchorPrice(dir, pattern, 1, bandPrice, false));
      _DrawSignalArrowForPattern(dir, pattern, Time[0], _SignalVisualAnchorPrice(dir, pattern, 0, bandPrice, true));
   }
}

double _EntryPriceForDirection(string direction)
{
   string dir = _NormalizeDirection(direction);
   if(dir == "call")
   {
      double askNow = MarketInfo(_Symbol, MODE_ASK);
      if(askNow <= 0.0) askNow = Ask;
      return(askNow);
   }

   double bidNow = MarketInfo(_Symbol, MODE_BID);
   if(bidNow <= 0.0) bidNow = Bid;
   return(bidNow);
}

int _VolumeDigitsFromStep(double step)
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

double _NormalizeScalperLots(double requestedLots)
{
   double minLot = MarketInfo(_Symbol, MODE_MINLOT);
   double maxLot = MarketInfo(_Symbol, MODE_MAXLOT);
   double stepLot = MarketInfo(_Symbol, MODE_LOTSTEP);
   if(minLot <= 0.0) minLot = 0.01;
   if(maxLot <= 0.0) maxLot = MathMax(minLot, requestedLots);
   if(stepLot <= 0.0) stepLot = 0.01;

   double lots = requestedLots;
   if(lots < minLot) lots = minLot;
   if(lots > maxLot) lots = maxLot;

   double steps = MathFloor(((lots - minLot) / stepLot) + 0.0000001);
   lots = minLot + (steps * stepLot);
   if(lots < minLot) lots = minLot;
   if(lots > maxLot) lots = maxLot;
   return(NormalizeDouble(lots, _VolumeDigitsFromStep(stepLot)));
}

bool _HasOpenScalperTrade()
{
   for(int i = OrdersTotal() - 1; i >= 0; i--)
   {
      if(!OrderSelect(i, SELECT_BY_POS, MODE_TRADES))
         continue;
      if(OrderSymbol() != _Symbol)
         continue;
      int type = OrderType();
      if(type == OP_BUY || type == OP_SELL)
         return(true);
   }
   return(false);
}

bool _TryOpenScalperTrade(string direction, string signalKey, string pattern)
{
   string dir = _NormalizeDirection(direction);
   if(dir == "unknown")
      return(false);

   if(_HasOpenScalperTrade())
   {
      if(InpEnableLog)
         Print("Scalper ignorado: ja existe ordem aberta em ", _Symbol, " signal_key=", signalKey);
      return(false);
   }

   RefreshRates();

   double pointValue = Point;
   if(pointValue <= 0.0)
   {
      if(InpEnableLog)
         Print("Scalper falhou: point invalido para ", _Symbol, " signal_key=", signalKey);
      return(false);
   }

   double volume = _NormalizeScalperLots(InpScalperLots);
   if(volume <= 0.0)
   {
      if(InpEnableLog)
         Print("Scalper falhou: lote invalido ", DoubleToString(InpScalperLots, 2), " em ", _Symbol);
      return(false);
   }

   int minStopPoints = (int)MathMax(0, MarketInfo(_Symbol, MODE_STOPLEVEL));
   int tpPoints = MathMax(MathMax(1, InpScalperTakeProfitPoints), minStopPoints);
   int slPoints = MathMax(MathMax(1, InpScalperStopLossPoints), minStopPoints);
   double price = _EntryPriceForDirection(dir);
   if(price <= 0.0)
   {
      if(InpEnableLog)
         Print("Scalper falhou: preco de entrada invalido em ", _Symbol, " signal_key=", signalKey);
      return(false);
   }

   int orderType = OP_BUY;
   double sl = 0.0;
   double tp = 0.0;
   if(dir == "call")
   {
      orderType = OP_BUY;
      sl = NormalizeDouble(price - (slPoints * pointValue), Digits);
      tp = NormalizeDouble(price + (tpPoints * pointValue), Digits);
   }
   else
   {
      orderType = OP_SELL;
      sl = NormalizeDouble(price + (slPoints * pointValue), Digits);
      tp = NormalizeDouble(price - (tpPoints * pointValue), Digits);
   }

   int ticket = OrderSend(_Symbol, orderType, volume, price, 20, sl, tp, "BB Scalper", 260607, 0, clrNONE);
   if(ticket < 0)
   {
      Print("Scalper falhou: sym=", _Symbol,
            " dir=", dir,
            " pattern=", pattern,
            " signal_key=", signalKey,
            " err=", IntegerToString(GetLastError()));
      return(false);
   }

   Print("Scalper aberto: sym=", _Symbol,
         " dir=", dir,
         " lot=", DoubleToString(volume, 2),
         " entry=", DoubleToString(price, Digits),
         " tp=", DoubleToString(tp, Digits),
         " sl=", DoubleToString(sl, Digits),
         " ticket=", IntegerToString(ticket),
         " pattern=", pattern,
         " signal_key=", signalKey);
   return(true);
}

void _ProcessPendingVirtualResult()
{
   if(!g_pendingActive) return;

   int shift = iBarShift(_Symbol, _Period, g_pendingEntryBarTime, true);
   if(shift < 0 || shift == 0) return;

   double closePrice = iClose(_Symbol, _Period, shift);
   if(closePrice <= 0.0) return;

   double entryPrice = g_pendingEntryPrice;
   if(g_pendingUseEntryBarOpen)
      entryPrice = iOpen(_Symbol, _Period, shift);
   if(entryPrice <= 0.0) return;

   double tol = MathMax(0, InpResultTolerancePoints) * Point;
   double diff = (g_pendingIsCall ? (closePrice - entryPrice) : (entryPrice - closePrice));
   string resultValue = "draw";
   if(diff > tol) resultValue = "win";
   else if(diff < -tol) resultValue = "loss";

   double profitEstimate = diff / Point;
   _SendCloudSignalResult(_Symbol,
      (g_pendingIsCall ? "call" : "put"),
      g_pendingSignalTf,
      g_pendingSignalTs,
      g_pendingSignalKey,
      resultValue,
      profitEstimate,
      closePrice,
      TimeCurrent(),
      g_pendingFonte);

   if(InpEnableLog)
      Print("Virtual pending fechado: ", _Symbol, " ", (g_pendingIsCall ? "call" : "put"), " result=", resultValue,
            " entry=", DoubleToString(entryPrice, Digits), " close=", DoubleToString(closePrice, Digits));

   g_skipLastResult = _ToUpper(resultValue);
   g_skipLastSymbol = _Symbol;
   g_skipLastSent = true;
   _ApplyResultToLocalScores(resultValue, g_pendingPattern);
   _UpdateLossBlockState(resultValue);
   _SyncGlobalScoreboard();
   _RefreshChartUi();

   g_pendingActive = false;
   g_pendingIsCall = false;
   g_pendingEntryPrice = 0.0;
   g_pendingEntryBarTime = 0;
   g_pendingSignalTs = 0;
   g_pendingSignalKey = "";
   g_pendingSignalTf = "";
   g_pendingFonte = "";
   g_pendingPattern = "";
   g_pendingUseEntryBarOpen = false;
}

bool _SendCloudExecuteSignal(string symbol, string direction, string timeframe, double bandPrice, string levelId, datetime signalTs, string signalKey, string pattern, datetime touchBarTime)
{
   if(!g_panelSignalEnabled)
   {
      if(InpEnableLog)
         Print("Painel desligado: sinal nao enviado. pattern=", pattern);
      return(true);
   }

   string sym = _NormalizeSymbol(symbol);
   string dir = _NormalizeDirection(direction);
   string tf = _NormalizeTf(timeframe);
   string fonte = _ResolveSignalFonte("");
   if(StringLen(tf) == 0) tf = _GetTimeframeString();
   if(dir == "unknown") return(false);

   string json = "{";
   if(StringLen(StringTrimLeft(StringTrimRight(InpRobotId))) > 0)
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
   if(bandPrice > 0.0)
      json += ",\"level_price\":" + DoubleToString(bandPrice, Digits);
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
   if(ok)
   {
      Print("Sinal enviado (", sym, " ", dir, ") fonte=", fonte, " signal_key=", signalKey, " pattern=", pattern);
      _NotifySignal(sym, dir, tf);
   }
   return(ok);
}

bool _SendCloudSignalResult(string symbol, string direction, string timeframe, datetime signalTs, string signalKey, string resultValue, double profitEstimate, double closePrice, datetime resolvedTs, string fonte)
{
   if(!g_panelSignalEnabled)
      return(true);

   string sym = _NormalizeSymbol(symbol);
   string dir = _NormalizeDirection(direction);
   string tf = _NormalizeTf(timeframe);
   if(StringLen(tf) == 0) tf = _GetTimeframeString();
   string resultNorm = _ToLower(StringTrimLeft(StringTrimRight(resultValue)));
   if(resultNorm != "win" && resultNorm != "loss" && resultNorm != "draw" && resultNorm != "unknown")
      resultNorm = "unknown";
   if(StringLen(signalKey) == 0 || signalTs <= 0) return(false);
   if(_WasSignalResultSent(signalKey, resultNorm)) return(true);

   string json = "{";
   if(StringLen(StringTrimLeft(StringTrimRight(InpRobotId))) > 0)
      json += "\"robot_id\":\"" + InpRobotId + "\",";
   json += "\"symbol\":\"" + sym + "\"";
   json += ",\"direction\":\"" + dir + "\"";
   json += ",\"timeframe\":\"" + tf + "\"";
   json += ",\"timestamp\":" + IntegerToString((int)signalTs);
   json += ",\"event\":\"signal_result\"";
   json += ",\"signal_key\":\"" + signalKey + "\"";
   json += ",\"result\":\"" + resultNorm + "\"";
   json += ",\"profit_estimate\":" + DoubleToString(profitEstimate, 2);
   json += ",\"close_price\":" + DoubleToString(closePrice, Digits);
   json += ",\"resolved_ts\":" + IntegerToString((int)resolvedTs);
   json += ",\"fonte\":\"" + _ResolveSignalFonte(fonte) + "\"";
   json += ",\"source\":\"metatrader\"";
   json += "}";

   string response = "";
   int status = 0;
   bool ok = _PostSignalJson(json, "Resultado", response, status);
   if(ok)
   {
      _MarkSignalResultSent(signalKey, resultNorm, resolvedTs);
      Print("Resultado enviado signal_key=", signalKey, " result=", resultNorm);
   }
   return(ok);
}

bool _PostSignalJson(string json, string requestLabel, string &responseText, int &statusCode)
{
   char data[];
   char result[];
   string result_headers;

   int len = StringLen(json);
   ArrayResize(data, len);
   for(int i=0; i<len; i++) data[i] = (char)StringGetCharacter(json, i);

   string headers = "Content-Type: application/json\r\n";
   headers += "Accept: application/json\r\n";
   headers += "Authorization: Bearer " + InpBearerToken + "\r\n";
   if(StringLen(StringTrimLeft(StringTrimRight(InpRobotId))) > 0)
      headers += "X-Robot-Id: " + InpRobotId + "\r\n";
   headers += "X-Client: mt4-bollinger-candles-bridge\r\n";

   if(InpVerboseSignals) Print(requestLabel, " HTTP req: url=", InpApiUrl, " json=", json);
   ResetLastError();
   statusCode = WebRequest("POST", InpApiUrl, headers, 3000, data, result, result_headers);
   responseText = CharArrayToString(result);

   if(statusCode == -1)
   {
      int err = GetLastError();
      if(err == 4060)
         Print("URL nao autorizada. Adicione 'https://gcsoftwares.com' em Ferramentas -> Opcoes -> Experts -> Permitir WebRequest.");
      else
         Print("Falha ao enviar WebRequest. Codigo: ", err);
      return(false);
   }

   if(statusCode >= 200 && statusCode < 300)
   {
      if(InpVerboseSignals) Print(requestLabel, " HTTP OK ", statusCode, " resp: ", responseText);
      return(true);
   }

   Print(requestLabel, " HTTP FAIL ", statusCode, ". Resposta: ", responseText);
   return(false);
}

void _NotifySignal(string symbol, string direction, string timeframe)
{
   string dirUp = _ToUpper(StringTrimLeft(StringTrimRight(direction)));
   double price = _EntryPriceForDirection(direction);
   string msg = "SINAL " + dirUp + " " + symbol + " " + timeframe + " preco=" + DoubleToString(price, Digits);
   if(InpEnableSignalAlert)
      Alert(msg);
   if(InpEnableSignalSound)
   {
      string snd = StringTrimLeft(StringTrimRight(InpSignalSoundFile));
      if(StringLen(snd) == 0) snd = "alert.wav";
      PlaySound(snd);
   }
}

string _ToUpper(string s)
{
   int n = StringLen(s);
   for(int i=0; i<n; i++)
   {
      int c = StringGetCharacter(s, i);
      if(c >= 97 && c <= 122) StringSetCharacter(s, i, (ushort)(c - 32));
   }
   return(s);
}

string _ToLower(string s)
{
   int n = StringLen(s);
   for(int i=0; i<n; i++)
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

string _ResolveSignalFonte(string fonteOverride)
{
   string fonte = StringTrimLeft(StringTrimRight(fonteOverride));
   if(StringLen(fonte) == 0) fonte = StringTrimLeft(StringTrimRight(InpSignalFonte));
   if(StringLen(fonte) == 0) fonte = "h4_wick_sma100";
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
   for(int i=0; i<StringLen(seed); i++)
   {
      int c = StringGetCharacter(seed, i);
      h = (int)(((h * 131) + c) % 16777215);
   }
   string out = _ToHex2((h >> 16) & 255) + _ToHex2((h >> 8) & 255) + _ToHex2(h & 255);
   return(_ToLower(out));
}

string _BuildSignalKey(string symbol, string direction, string timeframe, datetime signalTs, string levelId, int levelIndex, double levelPrice)
{
   string sym = _ToLower(_NormalizeSymbol(symbol));
   if(StringLen(sym) == 0) sym = _ToLower(_NormalizeSymbol(_Symbol));
   string dir = _NormalizeDirection(direction);
   string tf = _ToLower(_NormalizeTf(timeframe));
   if(StringLen(tf) == 0) tf = _ToLower(_GetTimeframeString());
   string seed = sym + "|" + dir + "|" + tf + "|" + IntegerToString((int)signalTs) + "|" + levelId + "|" + IntegerToString(levelIndex) + "|" + DoubleToString(levelPrice, Digits);
   return("sig_" + sym + "_" + dir + "_" + tf + "_" + IntegerToString((int)signalTs) + "_" + _SignalHashSuffix(seed));
}

string _SignalResultSentKey(string signalKey, string result)
{
   string safeSignalKey = "";
   for(int i=0; i<StringLen(signalKey); i++)
   {
      int c = StringGetCharacter(signalKey, i);
      bool ok = ((c >= 48 && c <= 57) || (c >= 65 && c <= 90) || (c >= 97 && c <= 122) || c == 95);
      safeSignalKey += (ok ? StringSubstr(signalKey, i, 1) : "_");
   }
   if(StringLen(safeSignalKey) == 0) safeSignalKey = "empty";
   string rid = StringTrimLeft(StringTrimRight(InpRobotId));
   if(StringLen(rid) == 0) rid = "robot";
   return("GC_SIG_RESULT_" + rid + "_" + safeSignalKey + "_" + _ToUpper(result));
}

bool _WasSignalResultSent(string signalKey, string result)
{
   string k = _SignalResultSentKey(signalKey, result);
   return(GlobalVariableCheck(k) && GlobalVariableGet(k) > 0.0);
}

void _MarkSignalResultSent(string signalKey, string result, datetime at)
{
   GlobalVariableSet(_SignalResultSentKey(signalKey, result), double(at));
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
   if(t == "10080") return("W1");
   if(t == "43200") return("MN1");
   if(t == "M1" || t == "M5" || t == "M15" || t == "M30" || t == "H1" || t == "H4" || t == "D1" || t == "W1" || t == "MN1") return(t);
   return("");
}
