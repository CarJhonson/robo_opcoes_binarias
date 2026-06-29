#property copyright "Copyright 2026, GC Softwares"
#property link      "https://gcsoftwares.com"
#property version   "1.00"
#property strict

input string InpApiUrl = "https://gcsoftwares.com/api/signals";
input string InpBearerToken = "wcClv0vHJmGSXTuDBJOAJXMj7EKg0lDP9kVwKzu9KUAGp4o3IyjBGhXjWgGG66oC";
input int    InpReloadSeconds = 30;
input int    InpTouchTolerancePoints = 0;
input string InpTouchPriceSource = "bid";
input bool   InpAutoRearmEnabled = false;
input int    InpAutoRearmSeconds = 300;
input int    InpCooldownSeconds = 20;
input bool   InpUseChartLevels = true;
input int    InpChartScanSeconds = 5;
input string InpChartCallPrefix = "GC_CALL_";
input string InpChartPutPrefix = "GC_PUT_";
input bool   InpChartUseColorFallback = false;
input bool   InpEnableChartPanel = true;
input int    InpPanelCorner = 0;
input int    InpPanelX = 10;
input int    InpPanelY = 20;
input int    InpPanelButtonW = 160;
input int    InpPanelButtonH = 24;
input string InpSignalTimeframeDefault = "M5";
input string InpSignalFonte = "suporte_resistencia";
input string InpLevelsApiUrl = "https://gcsoftwares.com/api/robot/levels/by-symbol-text";
input string InpLevelsApiMethod = "GET";
input bool   InpApiSendSymbol = true;
input string InpLevelsApiRobotId = "demo";
input string InpLevelsApiBearerToken = "JtBmavZn4QpZQZmgf82XMl3TtSwHd3B1xleFBICb0cuwCocLPeSOyT4M1rBPayAE";
input int    InpMinApiFetchSeconds = 30;
input int    InpApiBackoffSecondsOn429 = 30;
input int    InpApiCacheMaxAgeSeconds = 300;
input int    InpLogApiResponseHeadChars = 180;
input bool   InpPanelSyncEnabled = true;
input bool   InpPanelSyncOnInit = true;
input string InpPanelSyncEventsUrl = "https://gcsoftwares.com/api/robot/levels/events";
input string InpPanelSyncSnapshotUrl = "https://gcsoftwares.com/api/robot/levels/snapshot";
input string InpPanelSyncBearerToken = "";
input bool   InpPanelSyncVerbose = false;
input bool   InpEnableLog = true;
input int    InpLogIntervalSeconds = 60;
input int    InpLogReloadIntervalSeconds = 60;
input int    InpLogLevelsMaxItems = 20;
input bool   InpLogOnReload = true;
input bool   InpEnableSignalAlert = true;
input bool   InpEnableSignalSound = true;
input string InpSignalSoundFile = "alert.wav";
input bool   InpVerboseSignals = true;
input bool   InpEnableArmSignal = true;
input int    InpArmDistancePoints = 10;
input bool   InpSkipUntilLossCycleEnabled = false;
input bool   InpSkipUntilLossVerbose = true;
input bool   InpShowSkipUntilLossStatus = true;
input bool   InpDebugTouchBlocks = false;
input int    InpDebugTouchIntervalSeconds = 2;
input bool   InpDrawLevelsOnChart = true;
input int    InpLevelsLineWidth = 1;

bool   g_hasLevels = false;

double   g_callLevels[];
double   g_putLevels[];
bool     g_callTriggered[];
bool     g_putTriggered[];
bool     g_callArmed[];
bool     g_putArmed[];
datetime g_callLastSent[];
datetime g_putLastSent[];
datetime g_callLastBarSent[];
datetime g_putLastBarSent[];
datetime g_callArmLastAt[];
datetime g_putArmLastAt[];
bool     g_callArmActive[];
bool     g_putArmActive[];
datetime g_callArmSignalTs[];
datetime g_putArmSignalTs[];
string   g_callArmSignalKeys[];
string   g_putArmSignalKeys[];
string   g_callArmSignalTf[];
string   g_putArmSignalTf[];
string   g_callLevelIds[];
string   g_putLevelIds[];
datetime g_lastStatusLog = 0;
datetime g_lastReloadLog = 0;
string   g_lastLevelsSourceUsed = "";
string   g_lastApiUrlUsed = "";
bool     g_lastApiFetchOk = false;
int      g_lastApiHttpStatus = 0;
int      g_lastApiBytes = 0;
int      g_lastApiWebErr = 0;
datetime g_lastApiFetchAt = 0;
datetime g_apiBackoffUntil = 0;
string   g_lastApiResponseCache = "";
datetime g_lastApiResponseAt = 0;
datetime g_lastParseFailLogAt = 0;
datetime g_lastTouchDebugLogAt = 0;
int      g_pendingPlaceDir = 0;
string   g_signalTimeframe = "";
double   g_lastAsk = 0.0;
double   g_lastBid = 0.0;
bool     g_cyclePendingActive = false;
bool     g_cyclePendingSent = false;
bool     g_cyclePendingIsCall = false;
double   g_cyclePendingLevel = 0.0;
datetime g_cyclePendingBarTime = 0;
string   g_cyclePendingLevelId = "";
string   g_cyclePendingSymbol = "";
int      g_cyclePendingTf = 0;
datetime g_cyclePendingSignalTs = 0;
string   g_cyclePendingSignalKey = "";
string   g_cyclePendingSignalTf = "";
string   g_cyclePendingFonte = "";
string   g_cycleLastResult = "";
bool     g_cycleLastResultSent = false;
datetime g_cycleLastResultAt = 0;
string   g_cycleLastResultSymbol = "";
bool     g_cycleLastResultManual = false;

int OnInit()
{
   int timerSeconds = (InpUseChartLevels ? (InpChartScanSeconds < 1 ? 1 : InpChartScanSeconds) : (InpReloadSeconds < 1 ? 1 : InpReloadSeconds));
   EventSetTimer(timerSeconds);
   if(InpEnableLog)
   {
      if(InpUseChartLevels)
         Print("Fonte de níveis=CHART call_prefix=", InpChartCallPrefix, " put_prefix=", InpChartPutPrefix);
      else
         Print("Fonte de níveis=API url=", InpLevelsApiUrl, " robot_id=", InpLevelsApiRobotId);
   }
   g_signalTimeframe = _NormalizeTf(InpSignalTimeframeDefault);
   _SkipCycleSyncLastResultFromGlobal();
   _SkipCycleSyncPendingFromGlobal();
   string gvTf = _TfKey();
   if(GlobalVariableCheck(gvTf))
   {
      string v = DoubleToString(GlobalVariableGet(gvTf), 0);
      g_signalTimeframe = _NormalizeTf(v);
   }
   if(StringLen(g_signalTimeframe) == 0) g_signalTimeframe = _GetTimeframeString();
   if(InpUseChartLevels && InpEnableChartPanel) _CreateChartPanel();
   _ReloadLevels();
   _UpdateSkipCycleStatusVisual();
   if(InpPanelSyncEnabled && InpPanelSyncOnInit) _PanelSyncSnapshot();
   return(INIT_SUCCEEDED);
}

void OnDeinit(const int reason)
{
   EventKillTimer();
   _SkipCycleSyncPendingFromGlobal();
   if(g_cyclePendingActive && _NormalizeSymbol(g_cyclePendingSymbol) == _NormalizeSymbol(_Symbol))
      _SetPendingLineVisual(false);
   _DeleteChartLevelLines();
   _DeleteChartPanel();
}

void _CreateLabel(string name, string text, int x, int y, color c, int fontSize)
{
   if(ObjectFind(0, name) < 0)
      ObjectCreate(0, name, OBJ_LABEL, 0, 0, 0);
   ObjectSetInteger(0, name, OBJPROP_CORNER, InpPanelCorner);
   ObjectSetInteger(0, name, OBJPROP_XDISTANCE, x);
   ObjectSetInteger(0, name, OBJPROP_YDISTANCE, y);
   ObjectSetString(0, name, OBJPROP_TEXT, text);
   ObjectSetInteger(0, name, OBJPROP_COLOR, c);
   ObjectSetInteger(0, name, OBJPROP_FONTSIZE, fontSize);
   ObjectSetInteger(0, name, OBJPROP_HIDDEN, false);
   ObjectSetInteger(0, name, OBJPROP_SELECTABLE, false);
}

void _CreateRectLabel(string name, int x, int y, int w, int h, color bg)
{
   if(ObjectFind(0, name) < 0)
      ObjectCreate(0, name, OBJ_RECTANGLE_LABEL, 0, 0, 0);
   ObjectSetInteger(0, name, OBJPROP_CORNER, InpPanelCorner);
   ObjectSetInteger(0, name, OBJPROP_XDISTANCE, x);
   ObjectSetInteger(0, name, OBJPROP_YDISTANCE, y);
   ObjectSetInteger(0, name, OBJPROP_XSIZE, w);
   ObjectSetInteger(0, name, OBJPROP_YSIZE, h);
   ObjectSetInteger(0, name, OBJPROP_BGCOLOR, bg);
   ObjectSetInteger(0, name, OBJPROP_COLOR, clrDimGray);
   ObjectSetInteger(0, name, OBJPROP_BORDER_TYPE, BORDER_FLAT);
   ObjectSetInteger(0, name, OBJPROP_HIDDEN, false);
   ObjectSetInteger(0, name, OBJPROP_SELECTABLE, false);
}

int _TfSeconds(int tf)
{
   switch(tf)
   {
      case PERIOD_M1: return(60);
      case PERIOD_M5: return(300);
      case PERIOD_M15: return(900);
      case PERIOD_M30: return(1800);
      case PERIOD_H1: return(3600);
      case PERIOD_H4: return(14400);
      case PERIOD_D1: return(86400);
      case PERIOD_W1: return(604800);
      case PERIOD_MN1: return(2592000);
   }
   return(60);
}

string _SkipCycleScope()
{
   string s = StringTrimLeft(StringTrimRight(InpLevelsApiRobotId));
   if(StringLen(s) == 0) s = StringTrimLeft(StringTrimRight(InpSignalFonte));
   if(StringLen(s) == 0) s = "default";
   return(s);
}

string _SkipCycleStateKey()
{
   return("GC_SKIP_LOSS_STATE_" + _SkipCycleScope());
}

string _SkipCycleLockKey()
{
   return("GC_SKIP_LOSS_LOCK_" + _SkipCycleScope());
}

string _SkipCyclePendingActiveKey()
{
   return("GC_SKIP_LOSS_PENDING_ACTIVE_" + _SkipCycleScope());
}

string _SkipCyclePendingSentKey()
{
   return("GC_SKIP_LOSS_PENDING_SENT_" + _SkipCycleScope());
}

string _SkipCyclePendingIsCallKey()
{
   return("GC_SKIP_LOSS_PENDING_ISCALL_" + _SkipCycleScope());
}

string _SkipCyclePendingLevelKey()
{
   return("GC_SKIP_LOSS_PENDING_LEVEL_" + _SkipCycleScope());
}

string _SkipCyclePendingBarTimeKey()
{
   return("GC_SKIP_LOSS_PENDING_BARTIME_" + _SkipCycleScope());
}

string _SkipCyclePendingTfKey()
{
   return("GC_SKIP_LOSS_PENDING_TF_" + _SkipCycleScope());
}

string _SkipCyclePendingSignalTsKey()
{
   return("GC_SKIP_LOSS_PENDING_SIGNAL_TS_" + _SkipCycleScope());
}

string _SkipCycleLastResultKey()
{
   return("GC_SKIP_LOSS_LAST_RESULT_" + _SkipCycleScope());
}

string _SkipCycleLastResultSentKey()
{
   return("GC_SKIP_LOSS_LAST_SENT_" + _SkipCycleScope());
}

string _SkipCycleLastResultAtKey()
{
   return("GC_SKIP_LOSS_LAST_AT_" + _SkipCycleScope());
}

string _SkipCycleLastResultOriginKey()
{
   return("GC_SKIP_LOSS_LAST_ORIGIN_" + _SkipCycleScope());
}

string _SkipCycleStateLabel(int st)
{
   if(st == 1) return("SEND_NEXT");
   return("WAIT_LOSS");
}

int _SkipCycleGetState()
{
   string k = _SkipCycleStateKey();
   if(!GlobalVariableCheck(k))
   {
      GlobalVariableSet(k, 0.0);
      return(0);
   }
   return((int)MathRound(GlobalVariableGet(k)));
}

void _SkipCycleSetState(int st)
{
   GlobalVariableSet(_SkipCycleStateKey(), double(st));
}

string _SkipCycleMetaFileName()
{
   string raw = _SkipCycleScope();
   string safe = "";
   for(int i=0; i<StringLen(raw); i++)
   {
      int c = StringGetCharacter(raw, i);
      bool ok = ((c >= 48 && c <= 57) || (c >= 65 && c <= 90) || (c >= 97 && c <= 122) || c == 95 || c == 45);
      safe += (ok ? StringSubstr(raw, i, 1) : "_");
   }
   if(StringLen(safe) == 0) safe = "default";
   return("gc_skip_loss_" + safe + ".csv");
}

void _SkipCycleLoadMetaStrings(string &lastSymbol, string &pendingSymbol, string &pendingSignalKey, string &pendingSignalTf, string &pendingFonte)
{
   lastSymbol = "";
   pendingSymbol = "";
   pendingSignalKey = "";
   pendingSignalTf = "";
   pendingFonte = "";

   int h = FileOpen(_SkipCycleMetaFileName(), FILE_COMMON|FILE_READ|FILE_CSV|FILE_ANSI, ';');
   if(h == INVALID_HANDLE) return;

   if(!FileIsEnding(h)) lastSymbol = StringTrimLeft(StringTrimRight(FileReadString(h)));
   if(!FileIsEnding(h)) pendingSymbol = StringTrimLeft(StringTrimRight(FileReadString(h)));
   if(!FileIsEnding(h)) pendingSignalKey = StringTrimLeft(StringTrimRight(FileReadString(h)));
   if(!FileIsEnding(h)) pendingSignalTf = StringTrimLeft(StringTrimRight(FileReadString(h)));
   if(!FileIsEnding(h)) pendingFonte = StringTrimLeft(StringTrimRight(FileReadString(h)));
   FileClose(h);
}

void _SkipCyclePersistMetaStrings()
{
   int h = FileOpen(_SkipCycleMetaFileName(), FILE_COMMON|FILE_WRITE|FILE_CSV|FILE_ANSI, ';');
   if(h == INVALID_HANDLE) return;
   FileWrite(h, g_cycleLastResultSymbol, g_cyclePendingSymbol, g_cyclePendingSignalKey, g_cyclePendingSignalTf, g_cyclePendingFonte);
   FileClose(h);
}

string _SkipCycleTfLabel(int tf)
{
   string out = _NormalizeTf(IntegerToString(tf));
   if(StringLen(out) == 0) out = "M" + IntegerToString(tf);
   return(out);
}

bool _SkipCyclePendingGlobalActive()
{
   string k = _SkipCyclePendingActiveKey();
   if(!GlobalVariableCheck(k)) return(false);
   return(MathRound(GlobalVariableGet(k)) != 0);
}

void _SkipCycleSyncLastResultFromGlobal()
{
   string lastSymbol = "";
   string pendingSymbol = "";
   string pendingSignalKey = "";
   string pendingSignalTf = "";
   string pendingFonte = "";
   _SkipCycleLoadMetaStrings(lastSymbol, pendingSymbol, pendingSignalKey, pendingSignalTf, pendingFonte);

   g_cycleLastResult = "";
   g_cycleLastResultSent = false;
   g_cycleLastResultAt = 0;
   g_cycleLastResultSymbol = lastSymbol;
   g_cycleLastResultManual = false;

   string resultKey = _SkipCycleLastResultKey();
   if(GlobalVariableCheck(resultKey))
   {
      int code = (int)MathRound(GlobalVariableGet(resultKey));
      if(code > 0) g_cycleLastResult = "WIN";
      else if(code < 0) g_cycleLastResult = "LOSS";
   }

   string sentKey = _SkipCycleLastResultSentKey();
   if(GlobalVariableCheck(sentKey))
      g_cycleLastResultSent = (MathRound(GlobalVariableGet(sentKey)) != 0);

   string atKey = _SkipCycleLastResultAtKey();
   if(GlobalVariableCheck(atKey))
      g_cycleLastResultAt = (datetime)MathRound(GlobalVariableGet(atKey));

   string originKey = _SkipCycleLastResultOriginKey();
   if(GlobalVariableCheck(originKey))
      g_cycleLastResultManual = (MathRound(GlobalVariableGet(originKey)) != 0);
}

void _SkipCycleClearLastResultGlobal()
{
   GlobalVariableDel(_SkipCycleLastResultKey());
   GlobalVariableDel(_SkipCycleLastResultSentKey());
   GlobalVariableDel(_SkipCycleLastResultAtKey());
   GlobalVariableDel(_SkipCycleLastResultOriginKey());
   g_cycleLastResult = "";
   g_cycleLastResultSent = false;
   g_cycleLastResultAt = 0;
   g_cycleLastResultSymbol = "";
   g_cycleLastResultManual = false;
   _SkipCyclePersistMetaStrings();
}

void _SkipCyclePersistLastResult(string result, bool sent, datetime at, string symbol, bool manual)
{
   int code = 0;
   string up = _ToUpper(StringTrimLeft(StringTrimRight(result)));
   if(up == "WIN") code = 1;
   else if(up == "LOSS") code = -1;

   GlobalVariableSet(_SkipCycleLastResultKey(), double(code));
   GlobalVariableSet(_SkipCycleLastResultSentKey(), (sent ? 1.0 : 0.0));
   GlobalVariableSet(_SkipCycleLastResultAtKey(), double(at));
   GlobalVariableSet(_SkipCycleLastResultOriginKey(), (manual ? 1.0 : 0.0));

   g_cycleLastResult = up;
   g_cycleLastResultSent = sent;
   g_cycleLastResultAt = at;
   g_cycleLastResultSymbol = StringTrimLeft(StringTrimRight(symbol));
   g_cycleLastResultManual = manual;
   _SkipCyclePersistMetaStrings();
}

void _SkipCycleClearLocalPending()
{
   g_cyclePendingActive = false;
   g_cyclePendingSent = false;
   g_cyclePendingIsCall = false;
   g_cyclePendingLevel = 0.0;
   g_cyclePendingBarTime = 0;
   g_cyclePendingLevelId = "";
   g_cyclePendingSymbol = "";
   g_cyclePendingTf = 0;
   g_cyclePendingSignalTs = 0;
   g_cyclePendingSignalKey = "";
   g_cyclePendingSignalTf = "";
   g_cyclePendingFonte = "";
}

void _SkipCycleClearPendingGlobal()
{
   GlobalVariableSet(_SkipCyclePendingActiveKey(), 0.0);
   GlobalVariableDel(_SkipCyclePendingSentKey());
   GlobalVariableDel(_SkipCyclePendingIsCallKey());
   GlobalVariableDel(_SkipCyclePendingLevelKey());
   GlobalVariableDel(_SkipCyclePendingBarTimeKey());
   GlobalVariableDel(_SkipCyclePendingTfKey());
   GlobalVariableDel(_SkipCyclePendingSignalTsKey());
   g_cyclePendingSymbol = "";
   g_cyclePendingSignalKey = "";
   g_cyclePendingSignalTf = "";
   g_cyclePendingFonte = "";
   _SkipCyclePersistMetaStrings();
}

void _SkipCyclePersistPendingGlobal()
{
   GlobalVariableSet(_SkipCyclePendingActiveKey(), 1.0);
   GlobalVariableSet(_SkipCyclePendingSentKey(), (g_cyclePendingSent ? 1.0 : 0.0));
   GlobalVariableSet(_SkipCyclePendingIsCallKey(), (g_cyclePendingIsCall ? 1.0 : 0.0));
   GlobalVariableSet(_SkipCyclePendingLevelKey(), g_cyclePendingLevel);
   GlobalVariableSet(_SkipCyclePendingBarTimeKey(), double(g_cyclePendingBarTime));
   GlobalVariableSet(_SkipCyclePendingTfKey(), double(g_cyclePendingTf));
    GlobalVariableSet(_SkipCyclePendingSignalTsKey(), double(g_cyclePendingSignalTs));
   _SkipCyclePersistMetaStrings();
}

void _SkipCycleSyncPendingFromGlobal()
{
   string lastSymbol = "";
   string pendingSymbol = "";
   string pendingSignalKey = "";
   string pendingSignalTf = "";
   string pendingFonte = "";
   _SkipCycleLoadMetaStrings(lastSymbol, pendingSymbol, pendingSignalKey, pendingSignalTf, pendingFonte);

   _SkipCycleClearLocalPending();
   if(!_SkipCyclePendingGlobalActive()) return;

   g_cyclePendingActive = true;
   g_cyclePendingSent = (GlobalVariableCheck(_SkipCyclePendingSentKey()) && MathRound(GlobalVariableGet(_SkipCyclePendingSentKey())) != 0);
   g_cyclePendingIsCall = (GlobalVariableCheck(_SkipCyclePendingIsCallKey()) && MathRound(GlobalVariableGet(_SkipCyclePendingIsCallKey())) != 0);
   if(GlobalVariableCheck(_SkipCyclePendingLevelKey())) g_cyclePendingLevel = GlobalVariableGet(_SkipCyclePendingLevelKey());
   if(GlobalVariableCheck(_SkipCyclePendingBarTimeKey())) g_cyclePendingBarTime = (datetime)MathRound(GlobalVariableGet(_SkipCyclePendingBarTimeKey()));
   if(GlobalVariableCheck(_SkipCyclePendingTfKey())) g_cyclePendingTf = (int)MathRound(GlobalVariableGet(_SkipCyclePendingTfKey()));
   if(GlobalVariableCheck(_SkipCyclePendingSignalTsKey())) g_cyclePendingSignalTs = (datetime)MathRound(GlobalVariableGet(_SkipCyclePendingSignalTsKey()));
   g_cyclePendingSymbol = pendingSymbol;
   g_cyclePendingSignalKey = pendingSignalKey;
   g_cyclePendingSignalTf = pendingSignalTf;
   g_cyclePendingFonte = pendingFonte;
}

void _SkipCycleManualSet(string result, string symbol)
{
   string sym = StringTrimLeft(StringTrimRight(symbol));
   if(StringLen(sym) == 0) sym = _Symbol;

   _SetPendingLineVisual(false);
   _SkipCycleReleaseLock();
   _SkipCycleClearPendingGlobal();
   _SkipCycleClearLocalPending();

   string up = _ToUpper(StringTrimLeft(StringTrimRight(result)));
   if(up == "WIN")
   {
      _SkipCycleSetState(0);
      _SkipCyclePersistLastResult("WIN", false, TimeCurrent(), sym, true);
      _SkipCycleLog(StringFormat("ajuste manual: ultimo=WIN sym=%s next_state=%s", sym, _SkipCycleStateLabel(_SkipCycleGetState())));
   }
   else if(up == "LOSS")
   {
      _SkipCycleSetState(1);
      _SkipCyclePersistLastResult("LOSS", false, TimeCurrent(), sym, true);
      _SkipCycleLog(StringFormat("ajuste manual: ultimo=LOSS sym=%s next_state=%s", sym, _SkipCycleStateLabel(_SkipCycleGetState())));
   }
   else
   {
      _SkipCycleSetState(0);
      _SkipCycleClearLastResultGlobal();
      _SkipCycleLog("ajuste manual: ciclo limpo; proximo toque sera avaliado automaticamente");
   }

   _UpdateSkipCycleStatusVisual();
}

bool _SkipCycleLockActive()
{
   if(_SkipCyclePendingGlobalActive()) return(true);
   string k = _SkipCycleLockKey();
   if(!GlobalVariableCheck(k)) return(false);
   double v = GlobalVariableGet(k);
   if(v <= 0.0)
   {
      GlobalVariableDel(k);
      return(false);
   }
   if(TimeCurrent() > (datetime)MathRound(v))
   {
      GlobalVariableDel(k);
      return(false);
   }
   return(true);
}

void _SkipCycleAcquireLock()
{
   int secs = _TfSeconds(Period());
   datetime exp = TimeCurrent() + MathMax(120, secs * 2);
   GlobalVariableSet(_SkipCycleLockKey(), double(exp));
}

void _SkipCycleReleaseLock()
{
   GlobalVariableDel(_SkipCycleLockKey());
}

void _SkipCycleLog(string msg)
{
   if(!InpEnableLog || !InpSkipUntilLossVerbose) return;
   Print("SkipUntilLoss: ", msg);
}

void _SkipCycleStartPending(bool isCall, double level, datetime barTime, bool sent, string levelId, datetime signalTs, string signalKey, string signalTf, string fonte)
{
   g_cyclePendingActive = true;
   g_cyclePendingSent = sent;
   g_cyclePendingIsCall = isCall;
   g_cyclePendingLevel = level;
   g_cyclePendingBarTime = barTime;
   g_cyclePendingLevelId = levelId;
   g_cyclePendingSymbol = _Symbol;
   g_cyclePendingTf = Period();
   g_cyclePendingSignalTs = signalTs;
   g_cyclePendingSignalKey = signalKey;
   g_cyclePendingSignalTf = signalTf;
   g_cyclePendingFonte = fonte;
   _SkipCyclePersistPendingGlobal();
   _SkipCycleAcquireLock();
   _SkipCycleLog(StringFormat("pending iniciado sym=%s dir=%s level=%s mode=%s state=%s",
      _Symbol,
      (isCall ? "CALL" : "PUT"),
      DoubleToString(level, Digits),
      (sent ? "sent" : "virtual"),
      _SkipCycleStateLabel(_SkipCycleGetState())));
   _SetPendingLineVisual(true);
   _UpdateSkipCycleStatusVisual();
}

void _SkipCycleClearPending()
{
   _SkipCycleClearPendingGlobal();
   _SkipCycleClearLocalPending();
}

string _FmtMMSS(int totalSeconds)
{
   if(totalSeconds < 0) totalSeconds = 0;
   int mm = totalSeconds / 60;
   int ss = totalSeconds % 60;
   return(StringFormat("%02d:%02d", mm, ss));
}

void _SetPendingLineVisual(bool active)
{
   if(!InpUseChartLevels) return;
   if(StringLen(g_cyclePendingLevelId) == 0) return;
   if(ObjectFind(0, g_cyclePendingLevelId) < 0) return;
   if(active)
   {
      ObjectSetInteger(0, g_cyclePendingLevelId, OBJPROP_COLOR, C'160,32,240');
      ObjectSetInteger(0, g_cyclePendingLevelId, OBJPROP_WIDTH, InpLevelsLineWidth + 1);
      return;
   }
   _SetChartLineArmedColor(g_cyclePendingLevelId, g_cyclePendingIsCall, false);
}

void _UpdateSkipCycleStatusVisual()
{
   _SkipCycleSyncLastResultFromGlobal();
   _SkipCycleSyncPendingFromGlobal();
   string box = "GC_UI_SKIP_BOX";
   string h1  = "GC_UI_SKIP_H1";
   string h2  = "GC_UI_SKIP_H2";
   string h3  = "GC_UI_SKIP_H3";
   string h4  = "GC_UI_SKIP_H4";
   string h5  = "GC_UI_SKIP_H5";

   if(!InpShowSkipUntilLossStatus)
   {
      ObjectDelete(0, box);
      ObjectDelete(0, h1);
      ObjectDelete(0, h2);
      ObjectDelete(0, h3);
      ObjectDelete(0, h4);
      ObjectDelete(0, h5);
      return;
   }

   int x = InpPanelX + InpPanelButtonW + 12;
   int y = InpPanelY;
   if(!InpEnableChartPanel)
   {
      x = InpPanelX;
      y = InpPanelY;
   }

   int st = _SkipCycleGetState();
   bool lockActive = _SkipCycleLockActive();
   color stateColor = (st == 1 ? clrLime : clrTomato);
   string line1 = "SkipUntilLoss: " + (InpSkipUntilLossCycleEnabled ? "ON" : "OFF");
   string line2 = "Estado: " + _SkipCycleStateLabel(st);
   string line3 = "Avaliando: " + (lockActive ? "SIM" : "NAO");
   if(g_cyclePendingActive)
   {
      int tfSecs = _TfSeconds(g_cyclePendingTf > 0 ? g_cyclePendingTf : Period());
      int rem = (int)((g_cyclePendingBarTime + tfSecs) - TimeCurrent());
      line3 += "  Fecha em " + _FmtMMSS(rem);
   }
   string line4 = "Em analise: ";
   if(g_cyclePendingActive)
   {
      int pd = (int)MarketInfo(g_cyclePendingSymbol, MODE_DIGITS);
      if(pd <= 0) pd = Digits;
      line4 += g_cyclePendingSymbol + " " + _SkipCycleTfLabel(g_cyclePendingTf) + " ";
      line4 += (g_cyclePendingIsCall ? "CALL " : "PUT ") + DoubleToString(g_cyclePendingLevel, pd) + " [" + (g_cyclePendingSent ? "sent" : "virtual") + "]";
   }
   else if(lockActive)
      line4 += "outro grafico";
   else
      line4 += "nenhum";

   string line5 = "Ultimo: -";
   if(StringLen(g_cycleLastResult) > 0)
   {
      string mode = (g_cycleLastResultManual ? "manual" : (g_cycleLastResultSent ? "sent" : "virtual"));
      string sym = (StringLen(g_cycleLastResultSymbol) > 0 ? " " + g_cycleLastResultSymbol : "");
      line5 = "Ultimo: " + g_cycleLastResult + sym + " [" + mode + "]";
   }

   _CreateRectLabel(box, x, y, 215, 84, C'35,35,35');
   _CreateLabel(h1, line1, x + 8, y + 6, clrWhite, 9);
   _CreateLabel(h2, line2, x + 8, y + 23, stateColor, 9);
   _CreateLabel(h3, line3, x + 8, y + 40, (lockActive ? clrGold : clrSilver), 8);
   _CreateLabel(h4, line4, x + 8, y + 56, clrWhite, 8);
   _CreateLabel(h5, line5, x + 8, y + 70, clrSilver, 8);
}

void _SkipCycleProcessPending()
{
   _SkipCycleSyncPendingFromGlobal();
   if(!g_cyclePendingActive) return;
   if(StringLen(g_cyclePendingSymbol) == 0 || g_cyclePendingTf <= 0 || g_cyclePendingBarTime <= 0) return;

   SymbolSelect(g_cyclePendingSymbol, true);
   int shift = iBarShift(g_cyclePendingSymbol, g_cyclePendingTf, g_cyclePendingBarTime, true);
   if(shift < 0 || shift == 0) return;

   double closePrice = iClose(g_cyclePendingSymbol, g_cyclePendingTf, shift);
   if(closePrice <= 0.0) return;

   double tol = InpTouchTolerancePoints * Point;
   if(tol < 0.0) tol = 0.0;
   double winThreshold = (g_cyclePendingIsCall ? (g_cyclePendingLevel + tol) : (g_cyclePendingLevel - tol));
   bool win = (g_cyclePendingIsCall ? (closePrice > winThreshold) : (closePrice < winThreshold));
   string resultEvent = (win ? "win" : "loss");
   int newState = (win ? 0 : 1);
   int pd = (int)MarketInfo(g_cyclePendingSymbol, MODE_DIGITS);
   if(pd <= 0) pd = Digits;
   string pendingTf = g_cyclePendingSignalTf;
   if(StringLen(pendingTf) == 0) pendingTf = _SkipCycleTfLabel(g_cyclePendingTf);
   datetime signalTs = g_cyclePendingSignalTs;
   if(signalTs <= 0) signalTs = g_cyclePendingBarTime;
   double profitEstimate = (g_cyclePendingIsCall ? (closePrice - g_cyclePendingLevel) : (g_cyclePendingLevel - closePrice)) / Point;
   string fonte = _ResolveSignalFonte(g_cyclePendingFonte);
   _SendCloudSignalResult(g_cyclePendingSymbol,
      (g_cyclePendingIsCall ? "call" : "put"),
      pendingTf,
      signalTs,
      g_cyclePendingSignalKey,
      resultEvent,
      profitEstimate,
      closePrice,
      TimeCurrent(),
      fonte);
   if(InpSkipUntilLossCycleEnabled)
      _SkipCycleSetState(newState);
   _SkipCyclePersistLastResult((win ? "WIN" : "LOSS"), g_cyclePendingSent, TimeCurrent(), g_cyclePendingSymbol, false);
   _SkipCycleLog(StringFormat("pending fechado sym=%s dir=%s level=%s tol=%s win_threshold=%s close=%s result=%s mode=%s next_state=%s",
      g_cyclePendingSymbol,
      (g_cyclePendingIsCall ? "CALL" : "PUT"),
      DoubleToString(g_cyclePendingLevel, pd),
      DoubleToString(tol, pd),
      DoubleToString(winThreshold, pd),
      DoubleToString(closePrice, pd),
      (win ? "WIN" : "LOSS"),
      (g_cyclePendingSent ? "sent" : "virtual"),
      _SkipCycleStateLabel(newState)));

   _SkipCycleReleaseLock();
   if(_NormalizeSymbol(g_cyclePendingSymbol) == _NormalizeSymbol(_Symbol))
      _SetPendingLineVisual(false);
   _SkipCycleClearPending();
   _UpdateSkipCycleStatusVisual();
}

void _ConsumeCallTouch(int idx, double level, datetime barTime, string lvlId)
{
   if(idx < ArraySize(g_callTriggered)) g_callTriggered[idx] = true;
   g_callLastSent[idx] = TimeCurrent();
   if(idx < ArraySize(g_callLastBarSent)) g_callLastBarSent[idx] = barTime;
   if(idx < ArraySize(g_callArmed)) g_callArmed[idx] = false;
   _ResetCallArmContext(idx, true);
   string k = _ArmingKey(_Symbol, "CALL", lvlId, level);
   if(InpAutoRearmEnabled && InpAutoRearmSeconds > 0)
      GlobalVariableSet(k, -double(TimeCurrent() + InpAutoRearmSeconds));
   else
      GlobalVariableSet(k, 0.0);
   if(InpUseChartLevels) _SetChartLineArmedColor(lvlId, true, false);
   if(StringLen(lvlId) > 0) _PanelSyncUpsert(lvlId, true, level, false);
}

void _ConsumePutTouch(int idx, double level, datetime barTime, string lvlId)
{
   if(idx < ArraySize(g_putTriggered)) g_putTriggered[idx] = true;
   g_putLastSent[idx] = TimeCurrent();
   if(idx < ArraySize(g_putLastBarSent)) g_putLastBarSent[idx] = barTime;
   if(idx < ArraySize(g_putArmed)) g_putArmed[idx] = false;
   _ResetPutArmContext(idx, true);
   string k = _ArmingKey(_Symbol, "PUT", lvlId, level);
   if(InpAutoRearmEnabled && InpAutoRearmSeconds > 0)
      GlobalVariableSet(k, -double(TimeCurrent() + InpAutoRearmSeconds));
   else
      GlobalVariableSet(k, 0.0);
   if(InpUseChartLevels) _SetChartLineArmedColor(lvlId, false, false);
   if(StringLen(lvlId) > 0) _PanelSyncUpsert(lvlId, false, level, false);
}

int _ArmSignalLifetimeSeconds()
{
   int seconds = InpCooldownSeconds;
   if(seconds < 5) seconds = 15;
   return(seconds);
}

void _ResetCallArmContext(int idx, bool resetLastAt)
{
   if(idx < 0) return;
   if(idx < ArraySize(g_callArmActive)) g_callArmActive[idx] = false;
   if(idx < ArraySize(g_callArmSignalTs)) g_callArmSignalTs[idx] = 0;
   if(idx < ArraySize(g_callArmSignalKeys)) g_callArmSignalKeys[idx] = "";
   if(idx < ArraySize(g_callArmSignalTf)) g_callArmSignalTf[idx] = "";
   if(resetLastAt && idx < ArraySize(g_callArmLastAt)) g_callArmLastAt[idx] = 0;
}

void _ResetPutArmContext(int idx, bool resetLastAt)
{
   if(idx < 0) return;
   if(idx < ArraySize(g_putArmActive)) g_putArmActive[idx] = false;
   if(idx < ArraySize(g_putArmSignalTs)) g_putArmSignalTs[idx] = 0;
   if(idx < ArraySize(g_putArmSignalKeys)) g_putArmSignalKeys[idx] = "";
   if(idx < ArraySize(g_putArmSignalTf)) g_putArmSignalTf[idx] = "";
   if(resetLastAt && idx < ArraySize(g_putArmLastAt)) g_putArmLastAt[idx] = 0;
}

void _SetCallArmContext(int idx, datetime signalTs, string signalKey, string signalTf)
{
   if(idx < 0) return;
   if(idx < ArraySize(g_callArmActive)) g_callArmActive[idx] = true;
   if(idx < ArraySize(g_callArmSignalTs)) g_callArmSignalTs[idx] = signalTs;
   if(idx < ArraySize(g_callArmSignalKeys)) g_callArmSignalKeys[idx] = signalKey;
   if(idx < ArraySize(g_callArmSignalTf)) g_callArmSignalTf[idx] = signalTf;
   if(idx < ArraySize(g_callArmLastAt)) g_callArmLastAt[idx] = TimeCurrent();
}

void _SetPutArmContext(int idx, datetime signalTs, string signalKey, string signalTf)
{
   if(idx < 0) return;
   if(idx < ArraySize(g_putArmActive)) g_putArmActive[idx] = true;
   if(idx < ArraySize(g_putArmSignalTs)) g_putArmSignalTs[idx] = signalTs;
   if(idx < ArraySize(g_putArmSignalKeys)) g_putArmSignalKeys[idx] = signalKey;
   if(idx < ArraySize(g_putArmSignalTf)) g_putArmSignalTf[idx] = signalTf;
   if(idx < ArraySize(g_putArmLastAt)) g_putArmLastAt[idx] = TimeCurrent();
}

bool _TryGetCallArmContext(int idx, datetime &signalTs, string &signalKey, string &signalTf)
{
   signalTs = 0;
   signalKey = "";
   signalTf = "";
   if(idx < 0) return(false);
   if(idx >= ArraySize(g_callArmActive) || !g_callArmActive[idx]) return(false);
   if(idx >= ArraySize(g_callArmSignalTs) || idx >= ArraySize(g_callArmSignalKeys) || idx >= ArraySize(g_callArmSignalTf)) return(false);
   if(g_callArmSignalTs[idx] <= 0 || StringLen(g_callArmSignalKeys[idx]) == 0) return(false);
   signalTs = g_callArmSignalTs[idx];
   signalKey = g_callArmSignalKeys[idx];
   signalTf = g_callArmSignalTf[idx];
   return(true);
}

bool _TryGetPutArmContext(int idx, datetime &signalTs, string &signalKey, string &signalTf)
{
   signalTs = 0;
   signalKey = "";
   signalTf = "";
   if(idx < 0) return(false);
   if(idx >= ArraySize(g_putArmActive) || !g_putArmActive[idx]) return(false);
   if(idx >= ArraySize(g_putArmSignalTs) || idx >= ArraySize(g_putArmSignalKeys) || idx >= ArraySize(g_putArmSignalTf)) return(false);
   if(g_putArmSignalTs[idx] <= 0 || StringLen(g_putArmSignalKeys[idx]) == 0) return(false);
   signalTs = g_putArmSignalTs[idx];
   signalKey = g_putArmSignalKeys[idx];
   signalTf = g_putArmSignalTf[idx];
   return(true);
}

void _RefreshCallArmContext(int idx, double priceNow, double level, bool touching, bool stillEligible)
{
   if(idx < 0) return;
   if(idx >= ArraySize(g_callArmActive) || !g_callArmActive[idx]) return;
   double band = MathMax(0.0, InpArmDistancePoints * Point);
   bool near = (band > 0.0 && MathAbs(priceNow - level) <= band);
   bool expired = false;
   int life = _ArmSignalLifetimeSeconds();
   if(idx < ArraySize(g_callArmLastAt) && g_callArmLastAt[idx] > 0 && (TimeCurrent() - g_callArmLastAt[idx]) >= life)
      expired = true;
   if(!stillEligible || expired || (!touching && !near))
      _ResetCallArmContext(idx, false);
}

void _RefreshPutArmContext(int idx, double priceNow, double level, bool touching, bool stillEligible)
{
   if(idx < 0) return;
   if(idx >= ArraySize(g_putArmActive) || !g_putArmActive[idx]) return;
   double band = MathMax(0.0, InpArmDistancePoints * Point);
   bool near = (band > 0.0 && MathAbs(priceNow - level) <= band);
   bool expired = false;
   int life = _ArmSignalLifetimeSeconds();
   if(idx < ArraySize(g_putArmLastAt) && g_putArmLastAt[idx] > 0 && (TimeCurrent() - g_putArmLastAt[idx]) >= life)
      expired = true;
   if(!stillEligible || expired || (!touching && !near))
      _ResetPutArmContext(idx, false);
}

bool _ArmSignalCooldownActive(datetime lastAt)
{
   int life = _ArmSignalLifetimeSeconds();
   if(lastAt <= 0 || life <= 0) return(false);
   return((TimeCurrent() - lastAt) < life);
}

void OnChartEvent(const int id, const long &lparam, const double &dparam, const string &sparam)
{
   if(!InpUseChartLevels) return;

   if(id == CHARTEVENT_CLICK)
   {
      if(g_pendingPlaceDir == 0) return;
      int x = (int)lparam;
      int y = (int)dparam;
      if(InpEnableChartPanel && _IsPointInPanel(x, y)) return;
      int sub = 0;
      datetime t = 0;
      double price = 0.0;
      bool ok = ChartXYToTimePrice(0, x, y, sub, t, price);
      if(ok && price > 0.0)
      {
         bool isCall = (g_pendingPlaceDir > 0);
         string lid = _CreateChartLevelLineAtPriceId(isCall, price);
         g_pendingPlaceDir = 0;
         _ReloadLevels();
         if(StringLen(lid) > 0) _PanelSyncUpsert(lid, isCall, price, true);
      }
      return;
   }

   if(id == CHARTEVENT_OBJECT_CLICK)
   {
      if(!InpEnableChartPanel) return;
      if(sparam == "GC_UI_TF")
      {
         g_signalTimeframe = _NextTf(g_signalTimeframe);
         if(StringLen(g_signalTimeframe) == 0) g_signalTimeframe = _GetTimeframeString();
         GlobalVariableSet(_TfKey(), (double)_TfToMinutes(g_signalTimeframe));
         _UpdateTfButton();
         return;
      }
      if(sparam == "GC_UI_ADD_CALL")
      {
         string txt = ObjectGetString(0, "GC_UI_PRICE_INPUT", OBJPROP_TEXT);
         double p = StrToDouble(_NormalizeDecimal(txt));
         if(p > 0.0)
         {
            string lid = _CreateChartLevelLineAtPriceId(true, p);
            ObjectSetString(0, "GC_UI_PRICE_INPUT", OBJPROP_TEXT, "");
            _ReloadLevels();
            if(StringLen(lid) > 0) _PanelSyncUpsert(lid, true, p, true);
            g_pendingPlaceDir = 0;
         }
         else
         {
            g_pendingPlaceDir = 1;
         }
         ObjectSetInteger(0, sparam, OBJPROP_STATE, false);
         return;
      }
      if(sparam == "GC_UI_ADD_PUT")
      {
         string txt2 = ObjectGetString(0, "GC_UI_PRICE_INPUT", OBJPROP_TEXT);
         double p2 = StrToDouble(_NormalizeDecimal(txt2));
         if(p2 > 0.0)
         {
            string lid2 = _CreateChartLevelLineAtPriceId(false, p2);
            ObjectSetString(0, "GC_UI_PRICE_INPUT", OBJPROP_TEXT, "");
            _ReloadLevels();
            if(StringLen(lid2) > 0) _PanelSyncUpsert(lid2, false, p2, true);
            g_pendingPlaceDir = 0;
         }
         else
         {
            g_pendingPlaceDir = -1;
         }
         ObjectSetInteger(0, sparam, OBJPROP_STATE, false);
         return;
      }
      if(sparam == "GC_UI_DEL_SEL")
      {
         _DeleteSelectedChartLevelLine();
         _ReloadLevels();
         return;
      }
      if(sparam == "GC_UI_DEL_ALL")
      {
         _DeleteAllChartLevelLines();
         _ReloadLevels();
         return;
      }
      if(sparam == "GC_UI_REARM_SEL")
      {
         _RearmSelectedChartLevelLine();
         _ReloadLevels();
         return;
      }
      if(sparam == "GC_UI_SKIP_LOSS")
      {
         string symLoss = ObjectGetString(0, "GC_UI_SKIP_SYMBOL", OBJPROP_TEXT);
         _SkipCycleManualSet("LOSS", symLoss);
         ObjectSetInteger(0, sparam, OBJPROP_STATE, false);
         return;
      }
      if(sparam == "GC_UI_SKIP_WIN")
      {
         string symWin = ObjectGetString(0, "GC_UI_SKIP_SYMBOL", OBJPROP_TEXT);
         _SkipCycleManualSet("WIN", symWin);
         ObjectSetInteger(0, sparam, OBJPROP_STATE, false);
         return;
      }
      if(sparam == "GC_UI_SKIP_AUTO")
      {
         string symAuto = ObjectGetString(0, "GC_UI_SKIP_SYMBOL", OBJPROP_TEXT);
         if(StringLen(StringTrimLeft(StringTrimRight(symAuto))) == 0)
            ObjectSetString(0, "GC_UI_SKIP_SYMBOL", OBJPROP_TEXT, _Symbol);
         _SkipCycleManualSet("AUTO", symAuto);
         ObjectSetInteger(0, sparam, OBJPROP_STATE, false);
         return;
      }
      return;
   }

   if(id == CHARTEVENT_OBJECT_DELETE || id == CHARTEVENT_OBJECT_DRAG || id == CHARTEVENT_OBJECT_CHANGE || id == CHARTEVENT_OBJECT_ENDEDIT)
   {
      if(_IsUiObject(sparam)) return;
      if(_IsManagedChartLine(sparam))
      {
         if(id == CHARTEVENT_OBJECT_DELETE)
         {
            bool isCallDel = _IsChartCallLine(sparam);
            double pDel = 0.0;
            bool armedDel = false;
            if(_TryGetLevelStateById(sparam, isCallDel, pDel, armedDel))
               _PanelSyncDelete(sparam, isCallDel, pDel);
            else
               _PanelSyncDelete(sparam, isCallDel, 0.0);
            _UnmarkChartLine(sparam);
            if(_IsChartCallLine(sparam)) GlobalVariableDel(_ArmingKey(_Symbol, "CALL", sparam, 0.0));
            if(_IsChartPutLine(sparam))  GlobalVariableDel(_ArmingKey(_Symbol, "PUT",  sparam, 0.0));
         }
         _ReloadLevels();
         if(id != CHARTEVENT_OBJECT_DELETE)
         {
            bool isCallUp = _IsChartCallLine(sparam);
            double pUp = ObjectGetDouble(0, sparam, OBJPROP_PRICE1);
            bool armedUp = true;
            _TryGetLevelStateById(sparam, isCallUp, pUp, armedUp);
            _PanelSyncUpsert(sparam, isCallUp, pUp, armedUp);
         }
         return;
      }
      return;
   }
}

bool _IsUiObject(string name)
{
   return(StringFind(name, "GC_UI_") == 0);
}

bool _IsPointInPanel(int x, int y)
{
   int w = (int)ChartGetInteger(0, CHART_WIDTH_IN_PIXELS, 0);
   int h = (int)ChartGetInteger(0, CHART_HEIGHT_IN_PIXELS, 0);
   int btnCount = 11;
   int panelW = InpPanelButtonW;
   int panelH = (InpPanelButtonH + 4) * btnCount - 4;

   int x0 = InpPanelX;
   int y0 = InpPanelY;
   if(InpPanelCorner == 1 || InpPanelCorner == 3) x0 = w - InpPanelX - panelW;
   if(InpPanelCorner == 2 || InpPanelCorner == 3) y0 = h - InpPanelY - panelH;

   if(x < x0 || x > (x0 + panelW)) return(false);
   if(y < y0 || y > (y0 + panelH)) return(false);
   return(true);
}

void _UpdateTfButton()
{
   if(ObjectFind(0, "GC_UI_TF") < 0) return;
   string tf = (StringLen(g_signalTimeframe) > 0 ? g_signalTimeframe : _GetTimeframeString());
   ObjectSetString(0, "GC_UI_TF", OBJPROP_TEXT, "TF: " + tf);
   ChartRedraw(0);
}

bool _IsChartCallLine(string name)
{
   return(StringFind(name, InpChartCallPrefix) == 0);
}

bool _IsChartPutLine(string name)
{
   return(StringFind(name, InpChartPutPrefix) == 0);
}

string _ChartLineKey(string name)
{
   return("GC_CHARTLINE_" + name);
}

void _MarkChartLine(string name)
{
   GlobalVariableSet(_ChartLineKey(name), 1.0);
}

void _UnmarkChartLine(string name)
{
   if(GlobalVariableCheck(_ChartLineKey(name))) GlobalVariableDel(_ChartLineKey(name));
}

bool _IsManagedChartLine(string name)
{
   if(!_IsChartCallLine(name) && !_IsChartPutLine(name)) return(false);
   return(GlobalVariableCheck(_ChartLineKey(name)));
}

bool _TryGetLevelStateById(string levelId, bool &isCall, double &price, bool &armed)
{
   for(int i=0; i<ArraySize(g_callLevelIds); i++)
   {
      if(g_callLevelIds[i] != levelId) continue;
      isCall = true;
      if(i < ArraySize(g_callLevels)) price = g_callLevels[i];
      armed = true;
      if(i < ArraySize(g_callArmed)) armed = g_callArmed[i];
      return(true);
   }
   for(int j=0; j<ArraySize(g_putLevelIds); j++)
   {
      if(g_putLevelIds[j] != levelId) continue;
      isCall = false;
      if(j < ArraySize(g_putLevels)) price = g_putLevels[j];
      armed = true;
      if(j < ArraySize(g_putArmed)) armed = g_putArmed[j];
      return(true);
   }
   return(false);
}

void _SetChartLineArmedColor(string name, bool isCall, bool armed)
{
   if(!InpUseChartLevels) return;
   if(StringLen(name) == 0) return;
   if(!_IsManagedChartLine(name)) return;
   if(ObjectFind(0, name) < 0) return;
   color c = (armed ? (isCall ? clrLime : clrRed) : clrBlack);
   ObjectSetInteger(0, name, OBJPROP_COLOR, c);
   ObjectSetInteger(0, name, OBJPROP_WIDTH, InpLevelsLineWidth);
}

void _SyncChartLineArmedColors()
{
   if(!InpUseChartLevels) return;
   for(int i=0; i<ArraySize(g_callLevels); i++)
   {
      string id = (i < ArraySize(g_callLevelIds) ? g_callLevelIds[i] : "");
      if(StringLen(id) == 0) continue;
      bool armed = true;
      if(i < ArraySize(g_callArmed)) armed = g_callArmed[i];
      _SetChartLineArmedColor(id, true, armed);
   }
   for(int j=0; j<ArraySize(g_putLevels); j++)
   {
      string id2 = (j < ArraySize(g_putLevelIds) ? g_putLevelIds[j] : "");
      if(StringLen(id2) == 0) continue;
      bool armed2 = true;
      if(j < ArraySize(g_putArmed)) armed2 = g_putArmed[j];
      _SetChartLineArmedColor(id2, false, armed2);
   }
}

string _NewChartLineName(bool isCall)
{
   string p = (isCall ? InpChartCallPrefix : InpChartPutPrefix);
   return(p + IntegerToString((int)TimeCurrent()) + "_" + IntegerToString((int)GetTickCount()));
}

void _CreateButton(string name, string text, int x, int y)
{
   if(ObjectFind(0, name) < 0)
      ObjectCreate(0, name, OBJ_BUTTON, 0, 0, 0);
   ObjectSetInteger(0, name, OBJPROP_CORNER, InpPanelCorner);
   ObjectSetInteger(0, name, OBJPROP_XDISTANCE, x);
   ObjectSetInteger(0, name, OBJPROP_YDISTANCE, y);
   ObjectSetInteger(0, name, OBJPROP_XSIZE, InpPanelButtonW);
   ObjectSetInteger(0, name, OBJPROP_YSIZE, InpPanelButtonH);
   ObjectSetString(0, name, OBJPROP_TEXT, text);
   ObjectSetInteger(0, name, OBJPROP_FONTSIZE, 8);
   ObjectSetInteger(0, name, OBJPROP_HIDDEN, false);
   ObjectSetInteger(0, name, OBJPROP_SELECTABLE, false);
   ObjectSetInteger(0, name, OBJPROP_STATE, false);
}

void _CreateEdit(string name, string text, int x, int y)
{
   if(ObjectFind(0, name) < 0)
      ObjectCreate(0, name, OBJ_EDIT, 0, 0, 0);
   ObjectSetInteger(0, name, OBJPROP_CORNER, InpPanelCorner);
   ObjectSetInteger(0, name, OBJPROP_XDISTANCE, x);
   ObjectSetInteger(0, name, OBJPROP_YDISTANCE, y);
   ObjectSetInteger(0, name, OBJPROP_XSIZE, InpPanelButtonW);
   ObjectSetInteger(0, name, OBJPROP_YSIZE, InpPanelButtonH);
   ObjectSetString(0, name, OBJPROP_TEXT, text);
   ObjectSetInteger(0, name, OBJPROP_FONTSIZE, 8);
   ObjectSetInteger(0, name, OBJPROP_ALIGN, ALIGN_CENTER);
   ObjectSetInteger(0, name, OBJPROP_READONLY, false);
   ObjectSetInteger(0, name, OBJPROP_HIDDEN, false);
   ObjectSetInteger(0, name, OBJPROP_SELECTABLE, false);
}

void _CreateChartPanel()
{
   int x = InpPanelX;
   int y = InpPanelY;
   _CreateButton("GC_UI_TF", "TF: " + (StringLen(g_signalTimeframe) > 0 ? g_signalTimeframe : _GetTimeframeString()), x, y);
   _CreateEdit("GC_UI_PRICE_INPUT", "", x, y + (InpPanelButtonH + 4) * 1);
   _CreateButton("GC_UI_ADD_CALL", "Inserir CALL", x, y + (InpPanelButtonH + 4) * 2);
   _CreateButton("GC_UI_ADD_PUT", "Inserir PUT", x, y + (InpPanelButtonH + 4) * 3);
   _CreateButton("GC_UI_DEL_SEL", "Remover selec.", x, y + (InpPanelButtonH + 4) * 4);
   _CreateButton("GC_UI_DEL_ALL", "Apagar todas", x, y + (InpPanelButtonH + 4) * 5);
   _CreateButton("GC_UI_REARM_SEL", "Rearmar selec.", x, y + (InpPanelButtonH + 4) * 6);
   _CreateEdit("GC_UI_SKIP_SYMBOL", _Symbol, x, y + (InpPanelButtonH + 4) * 7);
   _CreateButton("GC_UI_SKIP_LOSS", "Ciclo = LOSS", x, y + (InpPanelButtonH + 4) * 8);
   _CreateButton("GC_UI_SKIP_WIN", "Ciclo = WIN", x, y + (InpPanelButtonH + 4) * 9);
   _CreateButton("GC_UI_SKIP_AUTO", "Ciclo = AUTO", x, y + (InpPanelButtonH + 4) * 10);
   ChartRedraw(0);
}

void _DeleteChartPanel()
{
   int total = ObjectsTotal(0, 0, -1);
   for(int i=total-1; i>=0; i--)
   {
      string name = ObjectName(0, i, 0, -1);
      if(!_IsUiObject(name)) continue;
      ObjectDelete(0, name);
   }
}

void _CreateChartLevelLine(bool isCall)
{
   double price = (isCall ? Ask : Bid);
   if(price <= 0.0) price = (isCall ? MarketInfo(_Symbol, MODE_ASK) : MarketInfo(_Symbol, MODE_BID));
   if(price <= 0.0) return;
   _CreateChartLevelLineAtPrice(isCall, price);
}

void _CreateChartLevelLineAtPrice(bool isCall, double price)
{
   _CreateChartLevelLineAtPriceId(isCall, price);
}

string _CreateChartLevelLineAtPriceId(bool isCall, double price)
{
   if(price <= 0.0) return("");
   string name = _NewChartLineName(isCall);
   ObjectCreate(0, name, OBJ_HLINE, 0, 0, price);
   ObjectSetInteger(0, name, OBJPROP_COLOR, (isCall ? clrLime : clrRed));
   ObjectSetInteger(0, name, OBJPROP_WIDTH, InpLevelsLineWidth);
   ObjectSetInteger(0, name, OBJPROP_SELECTABLE, true);
   ObjectSetInteger(0, name, OBJPROP_SELECTED, true);
   _MarkChartLine(name);
   return(name);
}

void _DeleteSelectedChartLevelLine()
{
   int total = ObjectsTotal(0, 0, -1);
   for(int i=total-1; i>=0; i--)
   {
      string name = ObjectName(0, i, 0, -1);
      if(_IsUiObject(name)) continue;
      int type = (int)ObjectGetInteger(0, name, OBJPROP_TYPE);
      if(type != OBJ_HLINE) continue;
      bool sel = (bool)ObjectGetInteger(0, name, OBJPROP_SELECTED);
      if(!sel) continue;
      if(!_IsManagedChartLine(name)) continue;
      bool isCall = _IsChartCallLine(name);
      double price = ObjectGetDouble(0, name, OBJPROP_PRICE1);
      _PanelSyncDelete(name, isCall, price);
      ObjectDelete(0, name);
      _UnmarkChartLine(name);
      if(_IsChartCallLine(name)) GlobalVariableDel(_ArmingKey(_Symbol, "CALL", name, 0.0));
      if(_IsChartPutLine(name))  GlobalVariableDel(_ArmingKey(_Symbol, "PUT",  name, 0.0));
      return;
   }
}

void _DeleteAllChartLevelLines()
{
   int total = ObjectsTotal(0, 0, -1);
   for(int i=total-1; i>=0; i--)
   {
      string name = ObjectName(0, i, 0, -1);
      if(!_IsManagedChartLine(name)) continue;
      bool isCall = _IsChartCallLine(name);
      double price = ObjectGetDouble(0, name, OBJPROP_PRICE1);
      _PanelSyncDelete(name, isCall, price);
      ObjectDelete(0, name);
      _UnmarkChartLine(name);
      if(_IsChartCallLine(name)) GlobalVariableDel(_ArmingKey(_Symbol, "CALL", name, 0.0));
      if(_IsChartPutLine(name))  GlobalVariableDel(_ArmingKey(_Symbol, "PUT",  name, 0.0));
   }
}

void _RearmSelectedChartLevelLine()
{
   int total = ObjectsTotal(0, 0, -1);
   for(int i=total-1; i>=0; i--)
   {
      string name = ObjectName(0, i, 0, -1);
      if(!_IsManagedChartLine(name)) continue;
      int type = (int)ObjectGetInteger(0, name, OBJPROP_TYPE);
      if(type != OBJ_HLINE) continue;
      bool sel = (bool)ObjectGetInteger(0, name, OBJPROP_SELECTED);
      if(!sel) continue;

      bool isCall = _IsChartCallLine(name);
      bool isPut  = _IsChartPutLine(name);

      double price = ObjectGetDouble(0, name, OBJPROP_PRICE1);
      if(isCall)
      {
         GlobalVariableSet(_ArmingKey(_Symbol, "CALL", name, price), 1.0);
         for(int k=0; k<ArraySize(g_callLevelIds); k++)
         {
            if(g_callLevelIds[k] != name) continue;
            if(k < ArraySize(g_callArmed)) g_callArmed[k] = true;
            if(k < ArraySize(g_callTriggered)) g_callTriggered[k] = false;
            if(k < ArraySize(g_callLastSent)) g_callLastSent[k] = 0;
            if(k < ArraySize(g_callLastBarSent)) g_callLastBarSent[k] = 0;
            _ResetCallArmContext(k, true);
            break;
         }
         _SetChartLineArmedColor(name, true, true);
         _PanelSyncUpsert(name, true, price, true);
      }
      if(isPut)
      {
         GlobalVariableSet(_ArmingKey(_Symbol, "PUT", name, price), 1.0);
         for(int k2=0; k2<ArraySize(g_putLevelIds); k2++)
         {
            if(g_putLevelIds[k2] != name) continue;
            if(k2 < ArraySize(g_putArmed)) g_putArmed[k2] = true;
            if(k2 < ArraySize(g_putTriggered)) g_putTriggered[k2] = false;
            if(k2 < ArraySize(g_putLastSent)) g_putLastSent[k2] = 0;
            if(k2 < ArraySize(g_putLastBarSent)) g_putLastBarSent[k2] = 0;
            _ResetPutArmContext(k2, true);
            break;
         }
         _SetChartLineArmedColor(name, false, true);
         _PanelSyncUpsert(name, false, price, true);
      }
      return;
   }
}

void OnTimer()
{
   _SkipCycleProcessPending();
   _ReloadLevels();
   _ProcessAutoRearm();
   _UpdateSkipCycleStatusVisual();
}

void OnTick()
{
   double callPriceNow = Ask;
   double putPriceNow  = Bid;
   double prevAsk = g_lastAsk;
   double prevBid = g_lastBid;
   g_lastAsk = callPriceNow;
   g_lastBid = putPriceNow;
   if(!g_hasLevels) return;
   _ProcessAutoRearm();
   double tol = InpTouchTolerancePoints * Point;
   double nowLow = _TouchNowLow();
   double nowHigh = _TouchNowHigh();
   double prevLow = _TouchPrevLow(prevAsk, prevBid);
   double prevHigh = _TouchPrevHigh(prevAsk, prevBid);
   datetime barTime = iTime(_Symbol, Period(), 0);

   if(InpEnableLog && InpLogIntervalSeconds > 0 && (TimeCurrent() - g_lastStatusLog) >= InpLogIntervalSeconds)
   {
      _LogStatus(callPriceNow, putPriceNow);
      g_lastStatusLog = TimeCurrent();
   }

   for(int i=0; i<ArraySize(g_callLevels); i++)
   {
      double level = g_callLevels[i];
      string lvlId = (i < ArraySize(g_callLevelIds) ? g_callLevelIds[i] : "");
      bool touching = _TouchedRange(prevLow, prevHigh, nowLow, nowHigh, level, tol);
      bool blockedArmedPre = (i < ArraySize(g_callArmed) && !g_callArmed[i]);
      bool blockedSameBarPre = (i < ArraySize(g_callLastBarSent) && g_callLastBarSent[i] == barTime);
      bool blockedCooldownPre = (i < ArraySize(g_callLastSent) && InpCooldownSeconds > 0 && (TimeCurrent() - g_callLastSent[i]) < InpCooldownSeconds);
      bool armEligible = (InpEnableArmSignal && InpArmDistancePoints > 0 && !blockedArmedPre && !blockedSameBarPre && !blockedCooldownPre);
      if(armEligible && InpSkipUntilLossCycleEnabled)
      {
         if(_SkipCycleLockActive() || _SkipCycleGetState() != 1)
            armEligible = false;
      }
      _RefreshCallArmContext(i, callPriceNow, level, touching, armEligible);
      if(!touching && armEligible)
      {
         double armBand = MathMax(0.0, InpArmDistancePoints * Point);
         bool nearArm = (armBand > 0.0 && MathAbs(callPriceNow - level) <= armBand);
         bool armActive = (i < ArraySize(g_callArmActive) && g_callArmActive[i]);
         datetime armLastAt = (i < ArraySize(g_callArmLastAt) ? g_callArmLastAt[i] : 0);
         if(nearArm && !armActive && !_ArmSignalCooldownActive(armLastAt))
         {
            string tfArm = _GetSignalTimeframe();
            datetime signalTsArm = TimeCurrent();
            string signalKeyArm = _BuildSignalKey(_Symbol, "call", tfArm, signalTsArm, lvlId, i, level);
            if(_SendCloudSignalArmConfiguredFonte(_Symbol, "call", tfArm, level, i, lvlId, signalTsArm, signalKeyArm))
               _SetCallArmContext(i, signalTsArm, signalKeyArm, tfArm);
         }
      }
      if(touching)
      {
         bool canSend = true;
         bool blockedSkipCycle = false;
         bool blockedArmed = blockedArmedPre;
         bool blockedSameBar = blockedSameBarPre;
         bool blockedCooldown = blockedCooldownPre;
         if(blockedArmed) canSend = false;
         if(canSend && blockedSameBar) canSend = false;
         if(canSend && blockedCooldown) canSend = false;
         if(canSend)
         {
            string tf = _GetSignalTimeframe();
            string fonte = _ResolveSignalFonte(InpSignalFonte);
            datetime signalTs = 0;
            string signalKey = "";
            string armTf = "";
            if(_TryGetCallArmContext(i, signalTs, signalKey, armTf))
            {
               if(StringLen(armTf) > 0) tf = armTf;
            }
            else
            {
               signalTs = TimeCurrent();
               signalKey = _BuildSignalKey(_Symbol, "call", tf, signalTs, lvlId, i, level);
            }
            bool handledBySkipCycle = false;
            bool sendNow = true;
            if(InpSkipUntilLossCycleEnabled)
            {
               if(_SkipCycleLockActive())
               {
                  blockedSkipCycle = true;
                  _ConsumeCallTouch(i, level, barTime, lvlId);
                  _SkipCycleLog(StringFormat("toque CALL consumido durante avaliacao sym=%s level=%s; nao entra como proximo toque", _Symbol, DoubleToString(level, Digits)));
               }
               else
               {
                  sendNow = (_SkipCycleGetState() == 1);
                  handledBySkipCycle = true;
                  _SendCloudSignalConfiguredFonte(_Symbol, "call", tf, level, i, lvlId, sendNow, signalTs, signalKey);
                  _ConsumeCallTouch(i, level, barTime, lvlId);
               }
            }
            else
            {
               _SendCloudSignalConfiguredFonte(_Symbol, "call", tf, level, i, lvlId, true, signalTs, signalKey);
               _ConsumeCallTouch(i, level, barTime, lvlId);
               _SkipCycleStartPending(true, level, barTime, true, lvlId, signalTs, signalKey, tf, fonte);
            }
            if(handledBySkipCycle)
            {
               _SkipCycleStartPending(true, level, barTime, sendNow, lvlId, signalTs, signalKey, tf, fonte);
               if(!sendNow)
                  _SkipCycleLog(StringFormat("toque virtual CALL ignorado sym=%s level=%s aguardando LOSS para liberar envio", _Symbol, DoubleToString(level, Digits)));
            }
         }
         else if(_TouchDebugDue())
         {
            string reason = "";
            if(blockedArmed) reason += "disarmed;";
            if(blockedSameBar) reason += "same_bar;";
            if(blockedCooldown) reason += "cooldown;";
            if(blockedSkipCycle) reason += "skip_cycle_pending;";
            Print("Touch bloqueado CALL sym=", _Symbol, " lvl=", DoubleToString(level, Digits), " id=", lvlId, " ask=", DoubleToString(callPriceNow, Digits), " tolPts=", DoubleToString(InpTouchTolerancePoints, 0), " reason=", reason);
            g_lastTouchDebugLogAt = TimeCurrent();
         }
      }
   }

   for(int j=0; j<ArraySize(g_putLevels); j++)
   {
      double level = g_putLevels[j];
      string lvlId = (j < ArraySize(g_putLevelIds) ? g_putLevelIds[j] : "");
      bool touching = _TouchedRange(prevLow, prevHigh, nowLow, nowHigh, level, tol);
      bool blockedArmedPre = (j < ArraySize(g_putArmed) && !g_putArmed[j]);
      bool blockedSameBarPre = (j < ArraySize(g_putLastBarSent) && g_putLastBarSent[j] == barTime);
      bool blockedCooldownPre = (j < ArraySize(g_putLastSent) && InpCooldownSeconds > 0 && (TimeCurrent() - g_putLastSent[j]) < InpCooldownSeconds);
      bool armEligible = (InpEnableArmSignal && InpArmDistancePoints > 0 && !blockedArmedPre && !blockedSameBarPre && !blockedCooldownPre);
      if(armEligible && InpSkipUntilLossCycleEnabled)
      {
         if(_SkipCycleLockActive() || _SkipCycleGetState() != 1)
            armEligible = false;
      }
      _RefreshPutArmContext(j, putPriceNow, level, touching, armEligible);
      if(!touching && armEligible)
      {
         double armBand = MathMax(0.0, InpArmDistancePoints * Point);
         bool nearArm = (armBand > 0.0 && MathAbs(putPriceNow - level) <= armBand);
         bool armActive = (j < ArraySize(g_putArmActive) && g_putArmActive[j]);
         datetime armLastAt = (j < ArraySize(g_putArmLastAt) ? g_putArmLastAt[j] : 0);
         if(nearArm && !armActive && !_ArmSignalCooldownActive(armLastAt))
         {
            string tfArm = _GetSignalTimeframe();
            datetime signalTsArm = TimeCurrent();
            string signalKeyArm = _BuildSignalKey(_Symbol, "put", tfArm, signalTsArm, lvlId, j, level);
            if(_SendCloudSignalArmConfiguredFonte(_Symbol, "put", tfArm, level, j, lvlId, signalTsArm, signalKeyArm))
               _SetPutArmContext(j, signalTsArm, signalKeyArm, tfArm);
         }
      }
      if(touching)
      {
         bool canSend = true;
         bool blockedSkipCycle = false;
         bool blockedArmed = blockedArmedPre;
         bool blockedSameBar = blockedSameBarPre;
         bool blockedCooldown = blockedCooldownPre;
         if(blockedArmed) canSend = false;
         if(canSend && blockedSameBar) canSend = false;
         if(canSend && blockedCooldown) canSend = false;
         if(canSend)
         {
            string tf = _GetSignalTimeframe();
            string fonte = _ResolveSignalFonte(InpSignalFonte);
            datetime signalTs = 0;
            string signalKey = "";
            string armTf = "";
            if(_TryGetPutArmContext(j, signalTs, signalKey, armTf))
            {
               if(StringLen(armTf) > 0) tf = armTf;
            }
            else
            {
               signalTs = TimeCurrent();
               signalKey = _BuildSignalKey(_Symbol, "put", tf, signalTs, lvlId, j, level);
            }
            bool handledBySkipCycle = false;
            bool sendNow = true;
            if(InpSkipUntilLossCycleEnabled)
            {
               if(_SkipCycleLockActive())
               {
                  blockedSkipCycle = true;
                  _ConsumePutTouch(j, level, barTime, lvlId);
                  _SkipCycleLog(StringFormat("toque PUT consumido durante avaliacao sym=%s level=%s; nao entra como proximo toque", _Symbol, DoubleToString(level, Digits)));
               }
               else
               {
                  sendNow = (_SkipCycleGetState() == 1);
                  handledBySkipCycle = true;
                  _SendCloudSignalConfiguredFonte(_Symbol, "put", tf, level, j, lvlId, sendNow, signalTs, signalKey);
                  _ConsumePutTouch(j, level, barTime, lvlId);
               }
            }
            else
            {
               _SendCloudSignalConfiguredFonte(_Symbol, "put", tf, level, j, lvlId, true, signalTs, signalKey);
               _ConsumePutTouch(j, level, barTime, lvlId);
               _SkipCycleStartPending(false, level, barTime, true, lvlId, signalTs, signalKey, tf, fonte);
            }
            if(handledBySkipCycle)
            {
               _SkipCycleStartPending(false, level, barTime, sendNow, lvlId, signalTs, signalKey, tf, fonte);
               if(!sendNow)
                  _SkipCycleLog(StringFormat("toque virtual PUT ignorado sym=%s level=%s aguardando LOSS para liberar envio", _Symbol, DoubleToString(level, Digits)));
            }
         }
         else if(_TouchDebugDue())
         {
            string reason = "";
            if(blockedArmed) reason += "disarmed;";
            if(blockedSameBar) reason += "same_bar;";
            if(blockedCooldown) reason += "cooldown;";
            if(blockedSkipCycle) reason += "skip_cycle_pending;";
            Print("Touch bloqueado PUT sym=", _Symbol, " lvl=", DoubleToString(level, Digits), " id=", lvlId, " bid=", DoubleToString(putPriceNow, Digits), " tolPts=", DoubleToString(InpTouchTolerancePoints, 0), " reason=", reason);
            g_lastTouchDebugLogAt = TimeCurrent();
         }
      }
   }
}

bool _TouchedRange(double prevLow, double prevHigh, double nowLow, double nowHigh, double level, double tol)
{
   double band = tol;
   if(band < 0.0) band = 0.0;
   
   double low = level - band;
   double high = level + band;

   if(nowHigh >= low && nowLow <= high) return(true);

   if(prevLow <= 0.0 && prevHigh <= 0.0) return(false);

   if(prevLow > high && nowHigh < low) return(true);
   
   if(prevHigh < low && nowLow > high) return(true);
   return(false);
}

double _TouchNowLow()
{
   return(Bid);
}

double _TouchNowHigh()
{
   return(Bid);
}

double _TouchPrevLow(double prevAsk, double prevBid)
{
   return(prevBid);
}

double _TouchPrevHigh(double prevAsk, double prevBid)
{
   return(prevBid);
}

string _NormTouchMode(string s)
{
   StringTrimLeft(s);
   StringTrimRight(s);
   StringToLower(s);
   return(s);
}

void _ProcessAutoRearm()
{
   if(!InpAutoRearmEnabled || InpAutoRearmSeconds <= 0) return;
   datetime now = TimeCurrent();

   for(int i=0; i<ArraySize(g_callLevels); i++)
   {
      if(i < ArraySize(g_callArmed) && g_callArmed[i]) continue;
      string lvlId = (i < ArraySize(g_callLevelIds) ? g_callLevelIds[i] : "");
      double lvlPrice = g_callLevels[i];
      string k = _ArmingKey(_Symbol, "CALL", lvlId, lvlPrice);
      if(!GlobalVariableCheck(k)) continue;
      double v = GlobalVariableGet(k);
      if(v < 0.0 && (-v) <= now)
      {
         if(i < ArraySize(g_callArmed)) g_callArmed[i] = true;
         if(i < ArraySize(g_callTriggered)) g_callTriggered[i] = false;
         if(i < ArraySize(g_callLastSent)) g_callLastSent[i] = 0;
         if(i < ArraySize(g_callLastBarSent)) g_callLastBarSent[i] = 0;
         _ResetCallArmContext(i, true);
         GlobalVariableSet(k, 1.0);
         if(InpUseChartLevels) _SetChartLineArmedColor(lvlId, true, true);
         if(StringLen(lvlId) > 0) _PanelSyncUpsert(lvlId, true, lvlPrice, true);
      }
   }

   for(int j=0; j<ArraySize(g_putLevels); j++)
   {
      if(j < ArraySize(g_putArmed) && g_putArmed[j]) continue;
      string lvlId = (j < ArraySize(g_putLevelIds) ? g_putLevelIds[j] : "");
      double lvlPrice = g_putLevels[j];
      string k = _ArmingKey(_Symbol, "PUT", lvlId, lvlPrice);
      if(!GlobalVariableCheck(k)) continue;
      double v = GlobalVariableGet(k);
      if(v < 0.0 && (-v) <= now)
      {
         if(j < ArraySize(g_putArmed)) g_putArmed[j] = true;
         if(j < ArraySize(g_putTriggered)) g_putTriggered[j] = false;
         if(j < ArraySize(g_putLastSent)) g_putLastSent[j] = 0;
         if(j < ArraySize(g_putLastBarSent)) g_putLastBarSent[j] = 0;
         _ResetPutArmContext(j, true);
         GlobalVariableSet(k, 1.0);
         if(InpUseChartLevels) _SetChartLineArmedColor(lvlId, false, true);
         if(StringLen(lvlId) > 0) _PanelSyncUpsert(lvlId, false, lvlPrice, true);
      }
   }
}

void _ReloadLevels()
{
   string sym = _NormalizeSymbol(_Symbol);
   double newCalls[];
   double newPuts[];
   string newCallIds[];
   string newPutIds[];
   string sourceUsed = "";
   bool ok = false;
   if(InpUseChartLevels)
      ok = _LoadLevelsForSymbolFromChart(sym, newCalls, newPuts, newCallIds, newPutIds, sourceUsed);
   else
      ok = _LoadLevelsForSymbolFromApi(sym, newCalls, newPuts, newCallIds, newPutIds, sourceUsed);
   g_lastLevelsSourceUsed = sourceUsed;

   double eps = Point * 0.5;

   bool newCallTriggered[];
   datetime newCallLastSent[];
   datetime newCallLastBarSent[];
   datetime newCallArmLastAt[];
   bool newCallArmed[];
   bool newCallArmActive[];
   datetime newCallArmSignalTs[];
   string newCallArmSignalKeys[];
   string newCallArmSignalTf[];
   ArrayResize(newCallTriggered, ArraySize(newCalls));
   ArrayResize(newCallLastSent, ArraySize(newCalls));
   ArrayResize(newCallLastBarSent, ArraySize(newCalls));
   ArrayResize(newCallArmLastAt, ArraySize(newCalls));
   ArrayResize(newCallIds, ArraySize(newCalls)); // ensure sized
   ArrayResize(newCallArmed, ArraySize(newCalls));
   ArrayResize(newCallArmActive, ArraySize(newCalls));
   ArrayResize(newCallArmSignalTs, ArraySize(newCalls));
   ArrayResize(newCallArmSignalKeys, ArraySize(newCalls));
   ArrayResize(newCallArmSignalTf, ArraySize(newCalls));
   for(int i=0; i<ArraySize(newCalls); i++)
   {
      newCallTriggered[i] = false;
      newCallLastSent[i] = 0;
      newCallLastBarSent[i] = 0;
      newCallArmLastAt[i] = 0;
      newCallArmed[i] = true;
      newCallArmActive[i] = false;
      newCallArmSignalTs[i] = 0;
      newCallArmSignalKeys[i] = "";
      newCallArmSignalTf[i] = "";
      int oldIdx = _FindLevelIndexByIdOrPrice(g_callLevels, g_callLevelIds, newCalls[i], (i < ArraySize(newCallIds) ? newCallIds[i] : ""), eps);
      if(oldIdx >= 0)
      {
         if(oldIdx < ArraySize(g_callTriggered)) newCallTriggered[i] = g_callTriggered[oldIdx];
         if(oldIdx < ArraySize(g_callLastSent)) newCallLastSent[i] = g_callLastSent[oldIdx];
         if(oldIdx < ArraySize(g_callLastBarSent)) newCallLastBarSent[i] = g_callLastBarSent[oldIdx];
         if(oldIdx < ArraySize(g_callArmLastAt)) newCallArmLastAt[i] = g_callArmLastAt[oldIdx];
         if(oldIdx < ArraySize(g_callLevelIds) && i < ArraySize(newCallIds) && StringLen(newCallIds[i]) == 0) newCallIds[i] = g_callLevelIds[oldIdx];
         if(oldIdx < ArraySize(g_callArmed)) newCallArmed[i] = g_callArmed[oldIdx];
         if(oldIdx < ArraySize(g_callArmActive)) newCallArmActive[i] = g_callArmActive[oldIdx];
         if(oldIdx < ArraySize(g_callArmSignalTs)) newCallArmSignalTs[i] = g_callArmSignalTs[oldIdx];
         if(oldIdx < ArraySize(g_callArmSignalKeys)) newCallArmSignalKeys[i] = g_callArmSignalKeys[oldIdx];
         if(oldIdx < ArraySize(g_callArmSignalTf)) newCallArmSignalTf[i] = g_callArmSignalTf[oldIdx];
      }
      else
      {
         string kid = (i < ArraySize(newCallIds) ? newCallIds[i] : "");
         string k = _ArmingKey(_Symbol, "CALL", kid, newCalls[i]);
         if(GlobalVariableCheck(k))
         {
            double v = GlobalVariableGet(k);
            newCallArmed[i] = (v >= 0.5);
         }
      }
   }

   bool newPutTriggered[];
   datetime newPutLastSent[];
   datetime newPutLastBarSent[];
   datetime newPutArmLastAt[];
   bool newPutArmed[];
   bool newPutArmActive[];
   datetime newPutArmSignalTs[];
   string newPutArmSignalKeys[];
   string newPutArmSignalTf[];
   ArrayResize(newPutTriggered, ArraySize(newPuts));
   ArrayResize(newPutLastSent, ArraySize(newPuts));
   ArrayResize(newPutLastBarSent, ArraySize(newPuts));
    ArrayResize(newPutArmLastAt, ArraySize(newPuts));
   ArrayResize(newPutIds, ArraySize(newPuts)); // ensure sized
   ArrayResize(newPutArmed, ArraySize(newPuts));
   ArrayResize(newPutArmActive, ArraySize(newPuts));
   ArrayResize(newPutArmSignalTs, ArraySize(newPuts));
   ArrayResize(newPutArmSignalKeys, ArraySize(newPuts));
   ArrayResize(newPutArmSignalTf, ArraySize(newPuts));
   for(int j=0; j<ArraySize(newPuts); j++)
   {
      newPutTriggered[j] = false;
      newPutLastSent[j] = 0;
      newPutLastBarSent[j] = 0;
      newPutArmLastAt[j] = 0;
      newPutArmed[j] = true;
      newPutArmActive[j] = false;
      newPutArmSignalTs[j] = 0;
      newPutArmSignalKeys[j] = "";
      newPutArmSignalTf[j] = "";
      int oldIdx = _FindLevelIndexByIdOrPrice(g_putLevels, g_putLevelIds, newPuts[j], (j < ArraySize(newPutIds) ? newPutIds[j] : ""), eps);
      if(oldIdx >= 0)
      {
         if(oldIdx < ArraySize(g_putTriggered)) newPutTriggered[j] = g_putTriggered[oldIdx];
         if(oldIdx < ArraySize(g_putLastSent)) newPutLastSent[j] = g_putLastSent[oldIdx];
         if(oldIdx < ArraySize(g_putLastBarSent)) newPutLastBarSent[j] = g_putLastBarSent[oldIdx];
         if(oldIdx < ArraySize(g_putArmLastAt)) newPutArmLastAt[j] = g_putArmLastAt[oldIdx];
         if(oldIdx < ArraySize(g_putLevelIds) && j < ArraySize(newPutIds) && StringLen(newPutIds[j]) == 0) newPutIds[j] = g_putLevelIds[oldIdx];
         if(oldIdx < ArraySize(g_putArmed)) newPutArmed[j] = g_putArmed[oldIdx];
         if(oldIdx < ArraySize(g_putArmActive)) newPutArmActive[j] = g_putArmActive[oldIdx];
         if(oldIdx < ArraySize(g_putArmSignalTs)) newPutArmSignalTs[j] = g_putArmSignalTs[oldIdx];
         if(oldIdx < ArraySize(g_putArmSignalKeys)) newPutArmSignalKeys[j] = g_putArmSignalKeys[oldIdx];
         if(oldIdx < ArraySize(g_putArmSignalTf)) newPutArmSignalTf[j] = g_putArmSignalTf[oldIdx];
      }
      else
      {
         string kid2 = (j < ArraySize(newPutIds) ? newPutIds[j] : "");
         string k2 = _ArmingKey(_Symbol, "PUT", kid2, newPuts[j]);
         if(GlobalVariableCheck(k2))
         {
            double v2 = GlobalVariableGet(k2);
            newPutArmed[j] = (v2 >= 0.5);
         }
      }
   }

   ArrayCopy(g_callLevels, newCalls);
   ArrayCopy(g_putLevels, newPuts);
   ArrayCopy(g_callTriggered, newCallTriggered);
   ArrayCopy(g_putTriggered, newPutTriggered);
   ArrayCopy(g_callLastSent, newCallLastSent);
   ArrayCopy(g_putLastSent, newPutLastSent);
   ArrayCopy(g_callLastBarSent, newCallLastBarSent);
   ArrayCopy(g_putLastBarSent, newPutLastBarSent);
   ArrayCopy(g_callArmLastAt, newCallArmLastAt);
   ArrayCopy(g_putArmLastAt, newPutArmLastAt);
   ArrayCopy(g_callArmActive, newCallArmActive);
   ArrayCopy(g_putArmActive, newPutArmActive);
   ArrayCopy(g_callArmSignalTs, newCallArmSignalTs);
   ArrayCopy(g_putArmSignalTs, newPutArmSignalTs);
   ArrayCopy(g_callArmSignalKeys, newCallArmSignalKeys);
   ArrayCopy(g_putArmSignalKeys, newPutArmSignalKeys);
   ArrayCopy(g_callArmSignalTf, newCallArmSignalTf);
   ArrayCopy(g_putArmSignalTf, newPutArmSignalTf);

   ArrayCopy(g_callLevelIds, newCallIds);
   ArrayCopy(g_putLevelIds, newPutIds);
   ArrayCopy(g_callArmed, newCallArmed);
   ArrayCopy(g_putArmed, newPutArmed);

   g_hasLevels = (ArraySize(g_callLevels) > 0 || ArraySize(g_putLevels) > 0);
   if(InpUseChartLevels) _SyncChartLineArmedColors();
   if(InpDrawLevelsOnChart && !InpUseChartLevels) _SyncChartLevelLines();

   if(_ReloadLogDue())
   {
      if(ok)
      {
         double callNow = Ask;
         double putNow  = Bid;
         double nearestCall = 0.0, nearestPut = 0.0;
         double distCallPts = 0.0, distPutPts = 0.0;
         _GetNearest(callNow, putNow, nearestCall, distCallPts, nearestPut, distPutPts);

         string used = (g_lastLevelsSourceUsed != "" ? g_lastLevelsSourceUsed : ("API:" + InpLevelsApiUrl));
         string msg = "FonteNiveis=API Src=" + used + " Symbol=" + _Symbol + " CALLs=" + IntegerToString(ArraySize(g_callLevels)) + " PUTs=" + IntegerToString(ArraySize(g_putLevels));
         if(nearestCall > 0.0) msg += " NearestCALL=" + DoubleToString(nearestCall, Digits) + " DistCALLpts=" + DoubleToString(distCallPts, 1);
         if(nearestPut  > 0.0) msg += " NearestPUT=" + DoubleToString(nearestPut, Digits) + " DistPUTpts=" + DoubleToString(distPutPts, 1);
         Print(msg);
         if(InpVerboseSignals)
         {
            Print("Levels CALL=", _LevelsList(g_callLevels, g_callLevelIds, InpLogLevelsMaxItems));
            Print("Levels PUT=", _LevelsList(g_putLevels, g_putLevelIds, InpLogLevelsMaxItems));
         }
      }
      else
      {
         if(g_lastLevelsSourceUsed == "")
            Print("Não foi possível ler a fonte de níveis para Symbol=", _Symbol, " (arquivo/url).");
         else
            Print("Sem níveis para Symbol=", _Symbol, " na fonte ", g_lastLevelsSourceUsed);
      }
      g_lastReloadLog = TimeCurrent();
   }
}

bool _ReloadLogDue()
{
   if(!InpEnableLog || !InpLogOnReload) return(false);
   int interval = InpLogReloadIntervalSeconds;
   if(interval < 1) interval = 60;
   return((TimeCurrent() - g_lastReloadLog) >= interval);
}

bool _TouchDebugDue()
{
   if(!InpEnableLog || !InpDebugTouchBlocks) return(false);
   int interval = InpDebugTouchIntervalSeconds;
   if(interval < 1) interval = 1;
   return((TimeCurrent() - g_lastTouchDebugLogAt) >= interval);
}

string _LevelLineName(string dir, string levelId, double price)
{
   string sym = _NormalizeSymbol(_Symbol);
   string d = _ToUpper(StringTrimLeft(StringTrimRight(dir)));
   string id = StringTrimLeft(StringTrimRight(levelId));
   if(StringLen(id) == 0) id = DoubleToString(price, Digits);
   return("GC_LVL_" + sym + "_" + d + "_" + id);
}

void _UpsertLevelLine(string name, double price, color c)
{
   if(ObjectFind(0, name) < 0)
   {
      ObjectCreate(0, name, OBJ_HLINE, 0, 0, price);
   }
   ObjectSetDouble(0, name, OBJPROP_PRICE1, price);
   ObjectSetInteger(0, name, OBJPROP_COLOR, c);
   ObjectSetInteger(0, name, OBJPROP_WIDTH, InpLevelsLineWidth);
}

bool _IsManagedLevelLine(string name)
{
   return(StringFind(name, "GC_LVL_" + _NormalizeSymbol(_Symbol) + "_") == 0);
}

bool _NameInList(string name, string &arr[])
{
   for(int i=0; i<ArraySize(arr); i++) if(arr[i] == name) return(true);
   return(false);
}

void _SyncChartLevelLines()
{
   string callNames[];
   string putNames[];
   ArrayResize(callNames, ArraySize(g_callLevels));
   ArrayResize(putNames, ArraySize(g_putLevels));

   for(int i=0; i<ArraySize(g_callLevels); i++)
   {
      string id = (i < ArraySize(g_callLevelIds) ? g_callLevelIds[i] : "");
      string nm = _LevelLineName("CALL", id, g_callLevels[i]);
      callNames[i] = nm;
      _UpsertLevelLine(nm, g_callLevels[i], clrLime);
   }
   for(int j=0; j<ArraySize(g_putLevels); j++)
   {
      string id2 = (j < ArraySize(g_putLevelIds) ? g_putLevelIds[j] : "");
      string nm2 = _LevelLineName("PUT", id2, g_putLevels[j]);
      putNames[j] = nm2;
      _UpsertLevelLine(nm2, g_putLevels[j], clrRed);
   }

   int total = ObjectsTotal(0, 0, -1);
   for(int k=total-1; k>=0; k--)
   {
      string on = ObjectName(0, k, 0, -1);
      if(!_IsManagedLevelLine(on)) continue;
      if(_NameInList(on, callNames)) continue;
      if(_NameInList(on, putNames)) continue;
      ObjectDelete(0, on);
   }
}

void _DeleteChartLevelLines()
{
   int total = ObjectsTotal(0, 0, -1);
   for(int k=total-1; k>=0; k--)
   {
      string on = ObjectName(0, k, 0, -1);
      if(!_IsManagedLevelLine(on)) continue;
      ObjectDelete(0, on);
   }
}

string _LevelsList(double &levels[], string &ids[], int maxItems)
{
   int n = ArraySize(levels);
   if(n <= 0) return("[]");
   int m = n;
   if(maxItems > 0) m = MathMin(maxItems, n);
   string out = "[";
   for(int i=0; i<m; i++)
   {
      if(i > 0) out += ", ";
      string p = DoubleToString(levels[i], Digits);
      string id = (i < ArraySize(ids) ? StringTrimLeft(StringTrimRight(ids[i])) : "");
      if(StringLen(id) > 0) out += p + "(" + id + ")";
      else out += p;
   }
   if(m < n) out += ", ... (+" + IntegerToString(n - m) + ")";
   out += "]";
   return(out);
}

bool _TryParseLine(string line, string &symbol, double &callPrice, double &putPrice)
{
   int sp = StringFind(line, " ");
   if(sp <= 0) return(false);
   symbol = StringTrimLeft(StringTrimRight(StringSubstr(line, 0, sp)));
   string rest = StringTrimLeft(StringSubstr(line, sp+1));
   string normalized = _NormalizeDecimal(rest);
   int idxCall = StringFind(normalized, "CALL");
   int idxPut  = StringFind(normalized, "PUT");
   double c = 0.0, p = 0.0;
   bool hasCall = (idxCall >= 0);
   bool hasPut  = (idxPut >= 0);
   if(hasCall) c = _ExtractNumber(normalized, idxCall + 4);
   if(hasPut)  p = _ExtractNumber(normalized, idxPut  + 3);
   if(hasCall && c == 0.0) hasCall = false;
   if(hasPut  && p == 0.0) hasPut  = false;

   if(!hasCall && !hasPut)
   {
      int idxCompra = StringFind(normalized, "COMPRA");
      int idxVenda  = StringFind(normalized, "VENDA");
      bool hasCompra = (idxCompra >= 0);
      bool hasVenda  = (idxVenda  >= 0);
      if(hasCompra) c = _ExtractNumber(normalized, idxCompra + 6);
      if(hasVenda)  p = _ExtractNumber(normalized, idxVenda  + 5);
      if(hasCompra && c == 0.0) hasCompra = false;
      if(hasVenda  && p == 0.0) hasVenda  = false;
      if(!hasCompra && !hasVenda) return(false);
   }
   if(c == 0.0 && p == 0.0) return(false);
   callPrice = c;
   putPrice  = p;
   return(true);
}

string _NormalizeDecimal(string s)
{
   string out = s;
   StringReplace(out, ",", ".");
   return(out);
}

bool _LoadLevelsForSymbolFromApi(string normSymbol, double &callLevels[], double &putLevels[], string &callIds[], string &putIds[], string &fileUsed)
{
   fileUsed = "API:" + (g_lastApiUrlUsed != "" ? g_lastApiUrlUsed : InpLevelsApiUrl);
   string response = "";
   bool fetched = _FetchLevelsFromApi(response);
   if(!fetched)
   {
      if(StringLen(g_lastApiResponseCache) > 0 && InpApiCacheMaxAgeSeconds > 0 && (TimeCurrent() - g_lastApiResponseAt) <= InpApiCacheMaxAgeSeconds)
      {
         if(_ReloadLogDue())
            Print("Níveis API: usando cache (falha no fetch). ÚltimoHTTP=", g_lastApiHttpStatus, " ÚltimoErro=", g_lastApiWebErr);
         response = g_lastApiResponseCache;
      }
      else
      {
         return(false);
      }
   }
   if(_ReloadLogDue())
      Print("Níveis API: ", (fetched ? "conectado OK" : "cache OK"), ". HTTP=", g_lastApiHttpStatus, " bytes=", g_lastApiBytes, " url=", g_lastApiUrlUsed);
   ArrayResize(callIds, 0);
   ArrayResize(putIds, 0);
   bool ok = _ParseLevelsFromTextOrJsonWithIds(response, normSymbol, callLevels, putLevels, callIds, putIds);
   bool hasLevelsKey = (StringFind(response, "\"levels\"") >= 0 || StringFind(response, "\"LEVELS\"") >= 0);
   if(!ok && InpEnableLog && InpLogApiResponseHeadChars > 0 && (TimeCurrent() - g_lastParseFailLogAt) >= 5)
   {
      g_lastParseFailLogAt = TimeCurrent();
      string up = _ToUpper(response);
      int cntApiSym = _CountOccurrences(up, "\"API_SYMBOL\"") + _CountOccurrences(response, "\"api_symbol\"");
      int cntBuy = _CountOccurrences(up, "\"BUY_PRICE\"") + _CountOccurrences(response, "\"buy_price\"");
      int cntSell = _CountOccurrences(up, "\"SELL_PRICE\"") + _CountOccurrences(response, "\"sell_price\"");
      Print("API níveis: parse=FAIL levels_key=", (hasLevelsKey ? "yes" : "no"), " api_symbol_count=", cntApiSym, " buy_price_count=", cntBuy, " sell_price_count=", cntSell, " symbol=", _Symbol);
      string head = response;
      if(StringLen(head) > InpLogApiResponseHeadChars) head = StringSubstr(head, 0, InpLogApiResponseHeadChars);
      Print("API níveis: resposta não interpretada (head): ", head);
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
   if(StringLen(StringTrimLeft(StringTrimRight(InpLevelsApiRobotId))) > 0)
      headers += "X-Robot-Id: " + InpLevelsApiRobotId + "\r\n";
   headers += "X-Client: mt4-expert-bridge\r\n";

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
         Print("Falha ao enviar WebRequest. Código: ", err);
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

bool _LoadLevelsForSymbolFromChart(string normSymbol, double &callLevels[], double &putLevels[], string &callIds[], string &putIds[], string &sourceUsed)
{
   sourceUsed = "CHART";
   ArrayResize(callLevels, 0);
   ArrayResize(putLevels, 0);
   ArrayResize(callIds, 0);
   ArrayResize(putIds, 0);

   int total = ObjectsTotal(0, 0, -1);
   for(int i=0; i<total; i++)
   {
      string name = ObjectName(0, i, 0, -1);
      int type = (int)ObjectGetInteger(0, name, OBJPROP_TYPE);
      if(type != OBJ_HLINE) continue;
      if(_IsUiObject(name)) continue;

      if(!_IsManagedChartLine(name)) continue;
      bool isCall = _IsChartCallLine(name);
      bool isPut  = _IsChartPutLine(name);

      double price = ObjectGetDouble(0, name, OBJPROP_PRICE1);
      if(price <= 0.0) continue;

      if(isCall)
      {
         int n1 = ArraySize(callLevels);
         ArrayResize(callLevels, n1+1);
         ArrayResize(callIds, n1+1);
         callLevels[n1] = price;
         callIds[n1] = name;
      }
      else
      {
         int n2 = ArraySize(putLevels);
         ArrayResize(putLevels, n2+1);
         ArrayResize(putIds, n2+1);
         putLevels[n2] = price;
         putIds[n2] = name;
      }
   }
   return(true);
}

int _CountOccurrences(string hay, string needle)
{
   int c = 0;
   int pos = 0;
   while(true)
   {
      int k = StringFind(hay, needle, pos);
      if(k < 0) break;
      c++;
      pos = k + StringLen(needle);
   }
   return(c);
}

int _FindLevelIndexByIdOrPrice(double &levels[], string &ids[], double value, string id, double eps)
{
   if(StringLen(StringTrimLeft(StringTrimRight(id))) > 0)
   {
      for(int i=0; i<ArraySize(ids); i++)
      {
         if(i < ArraySize(levels) && ids[i] == id) return(i);
      }
   }
   for(int j=0; j<ArraySize(levels); j++)
   {
      if(MathAbs(levels[j] - value) <= eps) return(j);
   }
   return(-1);
}

bool _FetchLevelsFromApi(string &responseText)
{
   string method = _ToUpper(StringTrimLeft(StringTrimRight(InpLevelsApiMethod)));
   if(method != "GET" && method != "POST") method = "GET";

   string url = InpLevelsApiUrl;
   if(StringLen(StringTrimLeft(StringTrimRight(InpLevelsApiRobotId))) > 0)
   {
      if(StringFind(url, "?") >= 0)
         url += "&robot_id=" + InpLevelsApiRobotId;
      else
         url += "?robot_id=" + InpLevelsApiRobotId;
   }
   if(StringLen(StringTrimLeft(StringTrimRight(_Symbol))) > 0)
   {
      if(StringFind(url, "?") >= 0)
         url += "&symbol=" + _UrlEncode(_Symbol);
      else
         url += "?symbol=" + _UrlEncode(_Symbol);
   }
   if(method == "GET")
   {
      string ts = IntegerToString((int)TimeCurrent());
      if(StringFind(url, "?") >= 0)
         url += "&_ts=" + ts;
      else
         url += "?_ts=" + ts;
   }
   g_lastApiUrlUsed = url;

   char data[];
   int timeoutMs = 1500;
   string headers = "Accept: text/plain, application/json\r\n";
   headers += "Cache-Control: no-cache\r\nPragma: no-cache\r\n";
   string bearer = StringTrimLeft(StringTrimRight(InpLevelsApiBearerToken));
   if(StringLen(bearer) == 0) bearer = InpBearerToken;
   if(StringLen(StringTrimLeft(StringTrimRight(bearer))) > 0)
      headers += "Authorization: Bearer " + bearer + "\r\n";

   if(method == "POST")
   {
      string json = "{}";
      if(InpApiSendSymbol) json = "{\"symbol\":\"" + _Symbol + "\"}";
      int len = StringLen(json);
      ArrayResize(data, len);
      for(int i=0; i<len; i++) data[i] = (char)StringGetCharacter(json, i);
      headers = "Content-Type: application/json\r\n" + headers;
   }
   else
   {
      ArrayResize(data, 0);
   }

   char result[];
   string result_headers;
   ResetLastError();
   g_lastApiFetchOk = false;
   g_lastApiHttpStatus = 0;
   g_lastApiBytes = 0;
   g_lastApiWebErr = 0;
   g_lastApiFetchAt = TimeCurrent();
   string gvBackoff = "GC_LEVELS_BACKOFF_" + InpLevelsApiRobotId;
   if(GlobalVariableCheck(gvBackoff))
   {
      datetime bo = (datetime)(long)GlobalVariableGet(gvBackoff);
      if(bo > g_apiBackoffUntil) g_apiBackoffUntil = bo;
   }
   if(g_apiBackoffUntil > 0 && TimeCurrent() < g_apiBackoffUntil)
   {
      g_lastApiWebErr = 0;
      if(_ReloadLogDue())
         Print("API níveis: aguardando backoff até ", TimeToString(g_apiBackoffUntil, TIME_SECONDS), " url=", url);
      return(false);
   }
   string gvLast = "GC_LEVELS_LAST_FETCH_" + InpLevelsApiRobotId;
   if(GlobalVariableCheck(gvLast))
   {
      datetime last = (datetime)(long)GlobalVariableGet(gvLast);
      if(last > g_lastApiResponseAt) g_lastApiResponseAt = last;
   }
   if(InpMinApiFetchSeconds > 0 && StringLen(g_lastApiResponseCache) > 0 && (TimeCurrent() - g_lastApiResponseAt) < InpMinApiFetchSeconds)
   {
      responseText = g_lastApiResponseCache;
      g_lastApiFetchOk = true;
      g_lastApiHttpStatus = 200;
      g_lastApiBytes = StringLen(responseText);
      if(_ReloadLogDue())
         Print("Níveis API: usando cache (rate-limit local). bytes=", g_lastApiBytes, " url=", url);
      return(true);
   }
   int res = WebRequest(method, url, headers, timeoutMs, data, result, result_headers);
   if(res == -1)
   {
      int err = GetLastError();
      g_lastApiWebErr = err;
      if(InpEnableLog)
      {
         if(err == 4060)
            Print("Falha WebRequest níveis: URL não autorizada. Adicione 'https://gcsoftwares.com' em Ferramentas -> Opções -> Experts -> Permitir WebRequest.");
         else
            Print("Falha WebRequest níveis. Método=", method, " URL=", url, " Erro=", err);
      }
      return(false);
   }
   g_lastApiHttpStatus = res;
   responseText = CharArrayToString(result);
   g_lastApiBytes = StringLen(responseText);
   if(res < 200 || res >= 300)
   {
      if(InpEnableLog) Print("API níveis retornou ", res, ". URL=", url, " Resposta: ", responseText);
      if(res == 429 && InpApiBackoffSecondsOn429 > 0)
      {
         g_apiBackoffUntil = TimeCurrent() + InpApiBackoffSecondsOn429;
         if(InpEnableLog) Print("API níveis: 429 (Too Many Attempts). Backoff por ", InpApiBackoffSecondsOn429, "s.");
         GlobalVariableSet(gvBackoff, (double)g_apiBackoffUntil);
      }
      return(false);
   }
   g_lastApiFetchOk = true;
   g_lastApiResponseCache = responseText;
   g_lastApiResponseAt = TimeCurrent();
   GlobalVariableSet(gvLast, (double)g_lastApiResponseAt);
   return(true);
}

bool _ParseLevelsFromTextOrJson(string content, string normSymbol, double &callLevels[], double &putLevels[])
{
   ArrayResize(callLevels, 0);
   ArrayResize(putLevels, 0);

   string text = content;
   StringReplace(text, "\r", "");

   if(_ParseLevelsFromPanelPlainText(text, normSymbol, callLevels, putLevels)) return(true);

   bool foundText = _ParseLevelsFromTextLines(text, normSymbol, callLevels, putLevels);
   if(foundText) return(true);

   if(_ParseLevelsFromPanelJson(text, normSymbol, callLevels, putLevels)) return(true);
   return(_ParseLevelsFromJson(text, normSymbol, callLevels, putLevels));
}

bool _ParseLevelsFromTextOrJsonWithIds(string content, string normSymbol, double &callLevels[], double &putLevels[], string &callIds[], string &putIds[])
{
   ArrayResize(callLevels, 0);
   ArrayResize(putLevels, 0);
   ArrayResize(callIds, 0);
   ArrayResize(putIds, 0);

   string text = content;
   StringReplace(text, "\r", "");

   if(_ParseLevelsFromPanelPlainTextWithIds(text, normSymbol, callLevels, putLevels, callIds, putIds)) return(true);

   bool foundPlain = _ParseLevelsFromTextOrJson(text, normSymbol, callLevels, putLevels);
   if(foundPlain)
   {
      ArrayResize(callIds, ArraySize(callLevels));
      ArrayResize(putIds, ArraySize(putLevels));
      for(int i=0;i<ArraySize(callIds);i++) callIds[i] = "";
      for(int j=0;j<ArraySize(putIds);j++)  putIds[j]  = "";
      return(true);
   }
   return(false);
}

bool _ParseLevelsFromPanelPlainTextWithIds(string text, string normSymbol, double &callLevels[], double &putLevels[], string &callIds[], string &putIds[])
{
   string t = StringTrimLeft(StringTrimRight(text));
   if(StringLen(t) == 0) return(false);
   if(_ToUpper(t) == "EMPTY") return(false);
   if(StringFind(t, "ID=") < 0) return(false);

   bool found = false;
   int start = 0;
   while(true)
   {
      int end = StringFind(t, "<>", start);
      string block = (end >= 0 ? StringSubstr(t, start, end - start) : StringSubstr(t, start));
      start = (end >= 0 ? end + 2 : start);

      block = StringTrimLeft(StringTrimRight(block));
      if(StringLen(block) > 0)
      {
         string enabledStr = _GetPipeField(block, "ENABLED");
         if(StringLen(enabledStr) > 0)
         {
            string eUp = _ToUpper(StringTrimLeft(StringTrimRight(enabledStr)));
            if(eUp == "0" || eUp == "FALSE" || eUp == "OFF")
            {
               if(end < 0) break;
               continue;
            }
         }
         string armedStr = _GetPipeField(block, "ARMED");
         if(StringLen(armedStr) > 0)
         {
            string aUp = _ToUpper(StringTrimLeft(StringTrimRight(armedStr)));
            if(aUp == "0" || aUp == "FALSE" || aUp == "OFF")
            {
               if(end < 0) break;
               continue;
            }
         }

         bool match = true;
         if(StringLen(normSymbol) > 0)
         {
            string iq = _GetPipeField(block, "IQ");
            string api = _GetPipeField(block, "API");
            if(StringLen(iq) > 0 || StringLen(api) > 0)
            {
               match = false;
               if(StringLen(iq) > 0 && _SymbolMatches(normSymbol, _NormalizeSymbol(iq))) match = true;
               if(!match && StringLen(api) > 0 && _SymbolMatches(normSymbol, _NormalizeSymbol(api))) match = true;
            }
         }

         if(match)
         {
            string id = _GetPipeField(block, "ID");
            double call = _ParsePriceOrZero(_GetPipeField(block, "CALL"));
            double put  = _ParsePriceOrZero(_GetPipeField(block, "PUT"));
            if(call > 0.0)
            {
               int n1 = ArraySize(callLevels);
               ArrayResize(callLevels, n1+1);
               ArrayResize(callIds, n1+1);
               callLevels[n1] = call;
               callIds[n1] = id;
               found = true;
            }
            if(put > 0.0)
            {
               int n2 = ArraySize(putLevels);
               ArrayResize(putLevels, n2+1);
               ArrayResize(putIds, n2+1);
               putLevels[n2] = put;
               putIds[n2] = id;
               found = true;
            }
         }
      }

      if(end < 0) break;
   }

   return(found);
}

bool _ParseLevelsFromPanelPlainText(string text, string normSymbol, double &callLevels[], double &putLevels[])
{
   string t = StringTrimLeft(StringTrimRight(text));
   if(StringLen(t) == 0) return(false);
   if(_ToUpper(t) == "EMPTY") return(false);
   if(StringFind(t, "ID=") < 0) return(false);

   bool found = false;
   int start = 0;
   while(true)
   {
      int end = StringFind(t, "<>", start);
      string block = (end >= 0 ? StringSubstr(t, start, end - start) : StringSubstr(t, start));
      start = (end >= 0 ? end + 2 : start);

      block = StringTrimLeft(StringTrimRight(block));
      if(StringLen(block) > 0)
      {
         string enabledStr = _GetPipeField(block, "ENABLED");
         if(StringLen(enabledStr) > 0)
         {
            string eUp = _ToUpper(StringTrimLeft(StringTrimRight(enabledStr)));
            if(eUp == "0" || eUp == "FALSE" || eUp == "OFF")
            {
               if(end < 0) break;
               continue;
            }
         }
         string armedStr2 = _GetPipeField(block, "ARMED");
         if(StringLen(armedStr2) > 0)
         {
            string aUp2 = _ToUpper(StringTrimLeft(StringTrimRight(armedStr2)));
            if(aUp2 == "0" || aUp2 == "FALSE" || aUp2 == "OFF")
            {
               if(end < 0) break;
               continue;
            }
         }

         bool match = true;
         if(StringLen(normSymbol) > 0)
         {
            string iq = _GetPipeField(block, "IQ");
            string api = _GetPipeField(block, "API");
            if(StringLen(iq) > 0 || StringLen(api) > 0)
            {
               match = false;
               if(StringLen(iq) > 0 && _SymbolMatches(normSymbol, _NormalizeSymbol(iq))) match = true;
               if(!match && StringLen(api) > 0 && _SymbolMatches(normSymbol, _NormalizeSymbol(api))) match = true;
            }
         }

         if(match)
         {
            double call = _ParsePriceOrZero(_GetPipeField(block, "CALL"));
            double put  = _ParsePriceOrZero(_GetPipeField(block, "PUT"));
            if(call > 0.0) { _AddUniqueLevel(callLevels, call); found = true; }
            if(put  > 0.0) { _AddUniqueLevel(putLevels, put); found = true; }
         }
      }

      if(end < 0) break;
   }

   return(found);
}

string _GetPipeField(string block, string key)
{
   string k = key + "=";
   int p = StringFind(block, k);
   if(p < 0) return("");
   int s = p + StringLen(k);
   int e = StringFind(block, "|", s);
   if(e < 0) e = StringLen(block);
   if(e < s) return("");
   return(StringSubstr(block, s, e - s));
}

double _ParsePriceOrZero(string s)
{
   string t = StringTrimLeft(StringTrimRight(s));
   if(StringLen(t) == 0) return(0.0);
   string u = _ToUpper(t);
   if(u == "NULL" || u == "NAN") return(0.0);
   t = _NormalizeDecimal(t);
   double v = StrToDouble(t);
   if(v <= 0.0) return(0.0);
   return(v);
}

bool _ParseLevelsFromPanelJson(string text, string normSymbol, double &callLevels[], double &putLevels[])
{
   int levelsIdx = StringFind(text, "\"levels\"");
   if(levelsIdx < 0) levelsIdx = StringFind(text, "\"LEVELS\"");
   if(levelsIdx < 0) return(false);

   bool found = false;
   string up = _ToUpper(text);
   _ScanJsonForKeyNumbers(text, up, "buy_price", callLevels, found);
   _ScanJsonForKeyNumbers(text, up, "sell_price", putLevels, found);
   if(!found)
   {
      _ScanJsonForKeyNumbers(text, up, "call", callLevels, found);
      _ScanJsonForKeyNumbers(text, up, "put", putLevels, found);
   }
   return(found);
}

bool _ParseLevelsFromTextLines(string text, string normSymbol, double &callLevels[], double &putLevels[])
{
   bool found = false;
   int start = 0;
   while(true)
   {
      int end = StringFind(text, "\n", start);
      string line = (end >= 0 ? StringSubstr(text, start, end - start) : StringSubstr(text, start));
      start = (end >= 0 ? end + 1 : start);

      if(StringLen(line) > 0)
      {
         string lUp = _ToUpper(line);
         string sToken;
         double c=0.0,p=0.0;
         if(_TryParseLine(lUp, sToken, c, p))
         {
            string normLineSym = _NormalizeSymbol(sToken);
            if(_SymbolMatches(normSymbol, normLineSym))
            {
               if(c>0) { _AddUniqueLevel(callLevels, c); found = true; }
               if(p>0) { _AddUniqueLevel(putLevels, p); found = true; }
            }
         }
      }

      if(end < 0) break;
   }
   return(found);
}

bool _ParseLevelsFromJson(string text, string normSymbol, double &callLevels[], double &putLevels[])
{
   string up = _ToUpper(text);
   bool found = false;
   int pos = 0;
   while(true)
   {
      int k = StringFind(up, "\"SYMBOL\"", pos);
      if(k < 0) break;

      int colon = StringFind(up, ":", k);
      if(colon < 0) { pos = k + 8; continue; }

      int q1 = StringFind(text, "\"", colon);
      if(q1 < 0) { pos = colon + 1; continue; }
      int q2 = StringFind(text, "\"", q1 + 1);
      if(q2 < 0) { pos = q1 + 1; continue; }

      string sym = StringSubstr(text, q1 + 1, q2 - q1 - 1);
      string normSym = _NormalizeSymbol(sym);

      int objEnd = StringFind(up, "}", q2);
      if(objEnd < 0) objEnd = StringLen(text) - 1;
      string obj = StringSubstr(text, k, objEnd - k + 1);
      string objUp = _ToUpper(obj);
      string objNorm = _NormalizeDecimal(objUp);

      if(_SymbolMatches(normSymbol, normSym))
      {
         double c = 0.0, p = 0.0;
         int idx;

         idx = StringFind(objUp, "\"PRECO_CALL\"");
         if(idx < 0) idx = StringFind(objUp, "\"CALL\"");
         if(idx < 0) idx = StringFind(objUp, "\"BUY\"");
         if(idx < 0) idx = StringFind(objUp, "\"COMPRA\"");
         if(idx >= 0) c = _ExtractNumber(objNorm, idx + 1);

         idx = StringFind(objUp, "\"PRECO_PUT\"");
         if(idx < 0) idx = StringFind(objUp, "\"PUT\"");
         if(idx < 0) idx = StringFind(objUp, "\"SELL\"");
         if(idx < 0) idx = StringFind(objUp, "\"VENDA\"");
         if(idx >= 0) p = _ExtractNumber(objNorm, idx + 1);

         if(c > 0.0) { _AddUniqueLevel(callLevels, c); found = true; }
         if(p > 0.0) { _AddUniqueLevel(putLevels, p); found = true; }
      }

      pos = objEnd + 1;
   }
   return(found);
}

int _FindPrevChar(string s, string ch, int from)
{
   if(from >= StringLen(s)) from = StringLen(s) - 1;
   for(int i=from; i>=0; i--)
   {
      if(StringSubstr(s, i, 1) == ch) return(i);
   }
   return(-1);
}

int _FindPrevSubstr(string hay, string needle, int from)
{
   if(from >= StringLen(hay)) from = StringLen(hay) - 1;
   for(int i=from; i>=0; i--)
   {
      int start = i - StringLen(needle) + 1;
      if(start < 0) continue;
      if(StringSubstr(hay, start, StringLen(needle)) == needle) return(start);
   }
   return(-1);
}

int _FindMatchingBrace(string s, int openPos)
{
   int depth = 0;
   int n = StringLen(s);
   for(int i=openPos; i<n; i++)
   {
      string c = StringSubstr(s, i, 1);
      if(c == "{") depth++;
      else if(c == "}")
      {
         depth--;
         if(depth == 0) return(i);
      }
   }
   return(-1);
}

int _FindMatchingBracket(string s, int openPos)
{
   int depth = 0;
   int n = StringLen(s);
   for(int i=openPos; i<n; i++)
   {
      string c = StringSubstr(s, i, 1);
      if(c == "[") depth++;
      else if(c == "]")
      {
         depth--;
         if(depth == 0) return(i);
      }
   }
   return(-1);
}

void _ScanJsonArrayForKeyNumbers(string arr, string arrUp, string key, double &outLevels[], bool &found)
{
   string needle = "\"" + _ToUpper(key) + "\"";
   int pos = 0;
   while(true)
   {
      int k = StringFind(arrUp, needle, pos);
      if(k < 0) break;
      double v = 0.0;
      if(_TryExtractNumberAfterKeyAt(arr, k, v))
      {
         if(v > 0.0)
         {
            _AddUniqueLevel(outLevels, v);
            found = true;
         }
      }
      pos = k + StringLen(needle);
   }
}

void _ScanJsonForKeyNumbers(string text, string textUp, string key, double &outLevels[], bool &found)
{
   string needle = "\"" + _ToUpper(key) + "\"";
   int pos = 0;
   while(true)
   {
      int k = StringFind(textUp, needle, pos);
      if(k < 0) break;
      double v = 0.0;
      if(_TryExtractNumberAfterKeyAt(text, k, v))
      {
         if(v > 0.0)
         {
            _AddUniqueLevel(outLevels, v);
            found = true;
         }
      }
      pos = k + StringLen(needle);
   }
}

bool _TryExtractNumberAfterKeyAt(string text, int keyPos, double &out)
{
   out = 0.0;
   int n = StringLen(text);
   if(keyPos < 0 || keyPos >= n) return(false);

   int i = keyPos;
   int maxScan = keyPos + 140;
   if(maxScan > n) maxScan = n;
   bool foundColon = false;
   for(; i<maxScan; i++)
   {
      if(StringSubstr(text, i, 1) == ":")
      {
         foundColon = true;
         i++;
         break;
      }
   }
   if(!foundColon) return(false);

   while(i < n)
   {
      string c = StringSubstr(text, i, 1);
      if(c != " " && c != "\t" && c != "\n" && c != "\r") break;
      i++;
   }
   if(i >= n) return(false);

   string token = "";
   string first = StringSubstr(text, i, 1);
   if(first == "\"")
   {
      int q2 = StringFind(text, "\"", i + 1);
      if(q2 < 0) return(false);
      token = StringSubstr(text, i + 1, q2 - i - 1);
   }
   else
   {
      int j = i;
      while(j < n)
      {
         int cc = StringGetCharacter(text, j);
         bool ok =
            (cc >= 48 && cc <= 57) ||  // 0-9
            cc == 46 ||                // .
            cc == 44 ||                // ,
            cc == 45 ||                // -
            cc == 43 ||                // +
            cc == 101 || cc == 69;     // e/E
         if(!ok) break;
         j++;
      }
      if(j <= i) return(false);
      token = StringSubstr(text, i, j - i);
   }

   string t = StringTrimLeft(StringTrimRight(token));
   string tUp = _ToUpper(t);
   if(tUp == "NULL" || tUp == "") return(false);
   t = _NormalizeDecimal(t);
   out = StrToDouble(t);
   return(out > 0.0);
}

bool _JsonGetString(string obj, string objUp, string key, string &out)
{
   out = "";
   string k = "\"" + _ToUpper(key) + "\"";
   int p = StringFind(objUp, k);
   if(p < 0) return(false);
   int colon = StringFind(objUp, ":", p + StringLen(k));
   if(colon < 0) return(false);
   int q1 = StringFind(obj, "\"", colon);
   if(q1 < 0) return(false);
   int q2 = StringFind(obj, "\"", q1 + 1);
   if(q2 < 0) return(false);
   out = StringSubstr(obj, q1 + 1, q2 - q1 - 1);
   return(true);
}

bool _JsonGetBool(string obj, string objUp, string key, bool &out)
{
   string k = "\"" + _ToUpper(key) + "\"";
   int p = StringFind(objUp, k);
   if(p < 0) return(false);
   int colon = StringFind(objUp, ":", p + StringLen(k));
   if(colon < 0) return(false);
   int i = colon + 1;
   while(i < StringLen(objUp))
   {
      string c = StringSubstr(objUp, i, 1);
      if(c != " " && c != "\t" && c != "\n" && c != "\r") break;
      i++;
   }
   string tail = StringSubstr(objUp, i, 5);
   if(StringFind(tail, "TRUE") == 0) { out = true; return(true); }
   if(StringFind(tail, "FALSE") == 0) { out = false; return(true); }
   string d = StringSubstr(objUp, i, 1);
   if(d == "1") { out = true; return(true); }
   if(d == "0") { out = false; return(true); }
   return(false);
}

bool _JsonGetNumber(string obj, string objUp, string key, double &out)
{
   out = 0.0;
   string k = "\"" + _ToUpper(key) + "\"";
   int p = StringFind(objUp, k);
   if(p < 0) return(false);
   int colon = StringFind(objUp, ":", p + StringLen(k));
   if(colon < 0) return(false);
   int i = colon + 1;
   while(i < StringLen(obj))
   {
      string c = StringSubstr(obj, i, 1);
      if(c != " " && c != "\t" && c != "\n" && c != "\r") break;
      i++;
   }
   if(i >= StringLen(obj)) return(false);
   string first = StringSubstr(obj, i, 1);
   string token = "";
   if(first == "\"")
   {
      int q2 = StringFind(obj, "\"", i + 1);
      if(q2 < 0) return(false);
      token = StringSubstr(obj, i + 1, q2 - i - 1);
   }
   else
   {
      int j = i;
      while(j < StringLen(obj))
      {
         string c = StringSubstr(obj, j, 1);
         if(c == "," || c == "}" || c == "\n" || c == "\r") break;
         token += c;
         j++;
      }
   }
   string t = StringTrimLeft(StringTrimRight(token));
   string tUp = _ToUpper(t);
   if(tUp == "NULL" || tUp == "") return(false);
   t = _NormalizeDecimal(t);
   out = StrToDouble(t);
   return(out > 0.0);
}

bool _ExtractJsonStringAfterKey(string win, string winUp, string key, string &out)
{
   out = "";
   string k = "\"" + _ToUpper(key) + "\"";
   int p = StringFind(winUp, k);
   if(p < 0) return(false);
   int colon = StringFind(winUp, ":", p + StringLen(k));
   if(colon < 0) return(false);
   int q1 = StringFind(win, "\"", colon);
   if(q1 < 0) return(false);
   int q2 = StringFind(win, "\"", q1 + 1);
   if(q2 < 0) return(false);
   out = StringSubstr(win, q1 + 1, q2 - q1 - 1);
   return(true);
}

bool _ExtractJsonBoolAfterKey(string win, string winUp, string key, bool &out)
{
   string k = "\"" + _ToUpper(key) + "\"";
   int p = StringFind(winUp, k);
   if(p < 0) return(false);
   int colon = StringFind(winUp, ":", p + StringLen(k));
   if(colon < 0) return(false);
   int i = colon + 1;
   while(i < StringLen(winUp))
   {
      string c = StringSubstr(winUp, i, 1);
      if(c != " " && c != "\t" && c != "\n" && c != "\r") break;
      i++;
   }
   string tail = _ToUpper(StringSubstr(win, i, 6));
   if(StringFind(tail, "TRUE") == 0) { out = true; return(true); }
   if(StringFind(tail, "FALSE") == 0) { out = false; return(true); }
   if(StringFind(tail, "\"ON\"") == 0) { out = true; return(true); }
   if(StringFind(tail, "\"OFF\"") == 0) { out = false; return(true); }
   string d = StringSubstr(winUp, i, 1);
   if(d == "1") { out = true; return(true); }
   if(d == "0") { out = false; return(true); }
   return(false);
}

bool _ExtractJsonNumberAfterKey(string win, string winUp, string key, double &out)
{
   out = 0.0;
   string k = "\"" + _ToUpper(key) + "\"";
   int p = StringFind(winUp, k);
   if(p < 0) return(false);
   int colon = StringFind(winUp, ":", p + StringLen(k));
   if(colon < 0) return(false);
   int i = colon + 1;
   while(i < StringLen(win))
   {
      string c = StringSubstr(win, i, 1);
      if(c != " " && c != "\t" && c != "\n" && c != "\r") break;
      i++;
   }
   if(i >= StringLen(win)) return(false);

   string token = "";
   string first = StringSubstr(win, i, 1);
   if(first == "\"")
   {
      int q2 = StringFind(win, "\"", i + 1);
      if(q2 < 0) return(false);
      token = StringSubstr(win, i + 1, q2 - i - 1);
   }
   else
   {
      int j = i;
      while(j < StringLen(win))
      {
         string c = StringSubstr(win, j, 1);
         if(c == "," || c == "}" || c == "]" || c == "\n" || c == "\r") break;
         token += c;
         j++;
      }
   }

   string t = StringTrimLeft(StringTrimRight(token));
   string tUp = _ToUpper(t);
   if(tUp == "NULL" || tUp == "") return(false);
   t = _NormalizeDecimal(t);
   out = StrToDouble(t);
   return(out > 0.0);
}

string _UrlEncode(string s)
{
   string out = "";
   int n = StringLen(s);
   for(int i=0; i<n; i++)
   {
      int c = StringGetCharacter(s, i);
      if((c >= 48 && c <= 57) || (c >= 65 && c <= 90) || (c >= 97 && c <= 122) || c == 45 || c == 95 || c == 46 || c == 126)
      {
         out += StringSubstr(s, i, 1);
      }
      else
      {
         out += "%" + _ToHex2(c);
      }
   }
   return(out);
}

string _ToHex2(int v)
{
   int b = v;
   if(b < 0) b = 0;
   if(b > 255) b = b % 256;
   string hex = "0123456789ABCDEF";
   int hi = (b >> 4) & 15;
   int lo = b & 15;
   return(StringSubstr(hex, hi, 1) + StringSubstr(hex, lo, 1));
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

void _GetNearest(double callPriceNow, double putPriceNow, double &nearestCall, double &distCallPts, double &nearestPut, double &distPutPts)
{
   nearestCall = 0.0;
   nearestPut  = 0.0;
   distCallPts = 0.0;
   distPutPts  = 0.0;

   double bestCall = 0.0;
   double bestPut  = 0.0;
   double bestCallDist = 0.0;
   double bestPutDist  = 0.0;

   for(int i=0; i<ArraySize(g_callLevels); i++)
   {
      double d = MathAbs(callPriceNow - g_callLevels[i]);
      if(bestCall == 0.0 || d < bestCallDist)
      {
         bestCall = g_callLevels[i];
         bestCallDist = d;
      }
   }

   for(int j=0; j<ArraySize(g_putLevels); j++)
   {
      double d = MathAbs(putPriceNow - g_putLevels[j]);
      if(bestPut == 0.0 || d < bestPutDist)
      {
         bestPut = g_putLevels[j];
         bestPutDist = d;
      }
   }

   if(bestCall > 0.0)
   {
      nearestCall = bestCall;
      distCallPts = bestCallDist / Point;
   }
   if(bestPut > 0.0)
   {
      nearestPut = bestPut;
      distPutPts = bestPutDist / Point;
   }
}

void _LogStatus(double callPriceNow, double putPriceNow)
{
   double nearestCall = 0.0, nearestPut = 0.0;
   double distCallPts = 0.0, distPutPts = 0.0;
   _GetNearest(callPriceNow, putPriceNow, nearestCall, distCallPts, nearestPut, distPutPts);

   string msg = "Status " + _Symbol + " Bid=" + DoubleToString(Bid, Digits) + " Ask=" + DoubleToString(Ask, Digits);
   msg += " CALLs=" + IntegerToString(ArraySize(g_callLevels)) + " PUTs=" + IntegerToString(ArraySize(g_putLevels));

   if(nearestCall > 0.0)
   {
      double delta = nearestCall - callPriceNow;
      msg += " NearestCALL=" + DoubleToString(nearestCall, Digits) + " DistCALLpts=" + DoubleToString(MathAbs(delta) / Point, 1);
   }
   if(nearestPut > 0.0)
   {
      double delta = putPriceNow - nearestPut;
      msg += " NearestPUT=" + DoubleToString(nearestPut, Digits) + " DistPUTpts=" + DoubleToString(MathAbs(delta) / Point, 1);
   }
   Print(msg);
}

double _ExtractNumber(string s, int start)
{
   int n = StringLen(s);
   string acc = "";
   for(int i=start; i<n; i++)
   {
      string ch = StringSubstr(s, i, 1);
      if((ch>="0" && ch<="9") || ch=="." )
         acc += ch;
      else
      {
         if(StringLen(acc)>0) break;
      }
   }
   if(StringLen(acc)==0) return(0.0);
   return(StrToDouble(acc));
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

string _ResolveSignalDirection(string direction, string levelId)
{
   string dir = _NormalizeDirection(direction);
   if(dir != "unknown") return(dir);

   string lid = _ToUpper(StringTrimLeft(StringTrimRight(levelId)));
   if(StringLen(lid) > 0)
   {
      if(StringFind(lid, "GC_CALL_") == 0 || StringFind(lid, "CALL") >= 0) return("call");
      if(StringFind(lid, "GC_PUT_") == 0 || StringFind(lid, "PUT") >= 0) return("put");
   }
   return("unknown");
}

string _ResolveDirectionFromSignalKey(string signalKey)
{
   string key = _ToLower(StringTrimLeft(StringTrimRight(signalKey)));
   if(StringLen(key) == 0) return("unknown");
   if(StringFind(key, "_call_") >= 0) return("call");
   if(StringFind(key, "_put_") >= 0) return("put");
   if(StringFind(key, "_buy_") >= 0) return("call");
   if(StringFind(key, "_sell_") >= 0) return("put");
   if(StringFind(key, "_up_") >= 0) return("call");
   if(StringFind(key, "_down_") >= 0) return("put");
   return("unknown");
}

string _ResolveSignalFonte(string fonteOverride)
{
   string fonte = StringTrimLeft(StringTrimRight(fonteOverride));
   if(StringLen(fonte) == 0) fonte = StringTrimLeft(StringTrimRight(InpSignalFonte));
   if(StringLen(fonte) == 0) fonte = "suporte_resistencia";
   return(fonte);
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

bool _LooksLikeBoolString(string s)
{
   string t = _ToLower(StringTrimLeft(StringTrimRight(s)));
   return(t == "true" || t == "false");
}

string _BuildSignalKey(string symbol, string direction, string timeframe, datetime signalTs, string levelId, int levelIndex, double levelPrice)
{
   string rawSymbol = StringTrimLeft(StringTrimRight(symbol));
   string rawDirection = StringTrimLeft(StringTrimRight(direction));
   string rawTf = StringTrimLeft(StringTrimRight(timeframe));
   string rawLevelId = StringTrimLeft(StringTrimRight(levelId));

   string sym = _ToLower(_NormalizeSymbol(rawSymbol));
   if(StringLen(sym) == 0 || _LooksLikeBoolString(sym))
      sym = _ToLower(_NormalizeSymbol(_Symbol));

   string dir = _ResolveSignalDirection(rawDirection, rawLevelId);
   if(dir == "unknown")
      dir = _ResolveDirectionFromSignalKey(rawLevelId);

   string tf = _ToLower(_NormalizeTf(rawTf));
   if(StringLen(tf) == 0) tf = _ToLower(_GetTimeframeString());
   if(_LooksLikeBoolString(tf))
      tf = _ToLower(_GetTimeframeString());

   string id = rawLevelId;
   string pricePart = DoubleToString(levelPrice, Digits);
   string seed = sym + "|" + dir + "|" + tf + "|" + IntegerToString((int)signalTs) + "|" + id + "|" + IntegerToString(levelIndex) + "|" + pricePart;
   string key = "sig_" + sym + "_" + dir + "_" + tf + "_" + IntegerToString((int)signalTs) + "_" + _SignalHashSuffix(seed);

   if(InpVerboseSignals && (dir == "unknown" || _LooksLikeBoolString(rawSymbol) || _LooksLikeBoolString(rawTf) || StringFind(key, "_unknown_") >= 0))
   {
      Print("BuildSignalKey: raw_symbol='", rawSymbol, "' raw_direction='", rawDirection, "' raw_tf='", rawTf,
            "' levelId='", rawLevelId, "' => sym='", sym, "' dir='", dir, "' tf='", tf, "' key='", key, "'");
   }
   return(key);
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
   return("GC_SIG_RESULT_" + _SkipCycleScope() + "_" + safeSignalKey + "_" + _ToUpper(result));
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

string _ArmingKey(string symbol, string dir, string levelId, double levelPrice)
{
   string sym = _NormalizeSymbol(symbol);
   string d = _ToUpper(StringTrimLeft(StringTrimRight(dir)));
   string id = StringTrimLeft(StringTrimRight(levelId));
   string idpart = id;
   if(StringLen(idpart) == 0) idpart = DoubleToString(levelPrice, Digits);
   string rid = StringTrimLeft(StringTrimRight(InpLevelsApiRobotId));
   if(StringLen(rid) == 0) rid = "robot";
   return("GC_ARM_" + rid + "_" + sym + "_" + d + "_" + idpart);
}

bool _SymbolMatches(string normBroker, string normFile)
{
   int lb = StringLen(normBroker);
   int lf = StringLen(normFile);
   if(lb==lf) return(normBroker==normFile);
   if(lb>lf) return(StringSubstr(normBroker,0,lf)==normFile);
   return(StringSubstr(normFile,0,lb)==normBroker);
}

int _FindLevelIndex(double &levels[], double level, double eps)
{
   for(int i=0; i<ArraySize(levels); i++)
   {
      if(MathAbs(levels[i] - level) <= eps) return(i);
   }
   return(-1);
}

void _AddUniqueLevel(double &levels[], double level)
{
   double eps = Point * 0.5;
   if(_FindLevelIndex(levels, level, eps) >= 0) return;
   int n = ArraySize(levels);
   ArrayResize(levels, n+1);
   levels[n] = level;
}

string _GetTimeframeString()
{
   switch(Period())
   {
      case PERIOD_M1:  return "M1";
      case PERIOD_M5:  return "M5";
      case PERIOD_M15: return "M15";
      case PERIOD_M30: return "M30";
      case PERIOD_H1:  return "H1";
      case PERIOD_H4:  return "H4";
      case PERIOD_D1:  return "D1";
      case PERIOD_W1:  return "W1";
      case PERIOD_MN1: return "MN1";
      default:         return "M" + IntegerToString(Period());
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

int _TfToMinutes(string tf)
{
   string t = _NormalizeTf(tf);
   if(t == "M1") return(1);
   if(t == "M5") return(5);
   if(t == "M15") return(15);
   if(t == "M30") return(30);
   if(t == "H1") return(60);
   if(t == "H4") return(240);
   if(t == "D1") return(1440);
   if(t == "W1") return(10080);
   if(t == "MN1") return(43200);
   return(0);
}

string _NextTf(string current)
{
   string c = _NormalizeTf(current);
   if(c == "M1") return("M5");
   if(c == "M5") return("M15");
   if(c == "M15") return("M30");
   if(c == "M30") return("H1");
   if(c == "H1") return("H4");
   if(c == "H4") return("D1");
   if(c == "D1") return("M1");
   return("M1");
}

string _TfKey()
{
   string rid = StringTrimLeft(StringTrimRight(InpLevelsApiRobotId));
   if(StringLen(rid) == 0) rid = "robot";
   return("GC_TF_" + rid + "_" + _NormalizeSymbol(_Symbol));
}

string _GetSignalTimeframe()
{
   string tf = _NormalizeTf(g_signalTimeframe);
   if(StringLen(tf) == 0) tf = _GetTimeframeString();
   return(tf);
}

string _PanelSyncBearer()
{
   string b = StringTrimLeft(StringTrimRight(InpPanelSyncBearerToken));
   if(StringLen(b) > 0) return(b);
   b = StringTrimLeft(StringTrimRight(InpLevelsApiBearerToken));
   if(StringLen(b) > 0) return(b);
   return(StringTrimLeft(StringTrimRight(InpBearerToken)));
}

bool _PanelSyncPost(string url, string json)
{
   if(!InpPanelSyncEnabled) return(false);
   string u = StringTrimLeft(StringTrimRight(url));
   if(StringLen(u) == 0) return(false);

   char data[];
   char result[];
   string result_headers;

   int len = StringLen(json);
   ArrayResize(data, len);
   for(int i=0; i<len; i++) data[i] = (char)StringGetCharacter(json, i);

   string headers = "Content-Type: application/json\r\n";
   headers += "Accept: application/json\r\n";
   string bearer = _PanelSyncBearer();
   if(StringLen(bearer) > 0) headers += "Authorization: Bearer " + bearer + "\r\n";
   string rid = StringTrimLeft(StringTrimRight(InpLevelsApiRobotId));
   if(StringLen(rid) > 0) headers += "X-Robot-Id: " + rid + "\r\n";
   headers += "X-Client: mt4-expert-bridge\r\n";

   if(InpPanelSyncVerbose) Print("PanelSync HTTP req: url=", u, " json=", json);
   ResetLastError();
   int res = WebRequest("POST", u, headers, 3000, data, result, result_headers);
   if(res == -1)
   {
      int err = GetLastError();
      if(InpEnableLog)
      {
         if(err == 4060)
            Print("Falha WebRequest panel-sync: URL não autorizada. Adicione 'https://gcsoftwares.com' em Ferramentas -> Opções -> Experts -> Permitir WebRequest.");
         else
            Print("Falha WebRequest panel-sync. URL=", u, " Erro=", err);
      }
      return(false);
   }
   if(res < 200 || res >= 300)
   {
      if(InpEnableLog && InpPanelSyncVerbose) Print("PanelSync HTTP FAIL ", res, " resp=", CharArrayToString(result));
      return(false);
   }
   if(InpPanelSyncVerbose) Print("PanelSync HTTP OK ", res);
   return(true);
}

void _PanelSyncUpsert(string levelId, bool isCall, double price, bool armed)
{
   if(!InpPanelSyncEnabled) return;
   string rid = StringTrimLeft(StringTrimRight(InpLevelsApiRobotId));
   if(StringLen(rid) == 0) rid = "robot";
   string tf = _GetSignalTimeframe();
   string dir = (isCall ? "call" : "put");
   int d = (int)MarketInfo(_Symbol, MODE_DIGITS);
   if(d <= 0) d = Digits;
   string json = "{\"robot_id\":\"" + rid + "\",\"source\":\"mt4\",\"symbol\":\"" + _Symbol + "\",\"event\":\"upsert\",\"level\":{";
   json += "\"level_id\":\"" + levelId + "\",\"direction\":\"" + dir + "\",\"price\":" + DoubleToString(price, d);
   json += ",\"armed\":" + (armed ? "true" : "false") + ",\"enabled\":true,\"timeframe\":\"" + tf + "\"";
   json += "}}";
   _PanelSyncPost(InpPanelSyncEventsUrl, json);
}

void _PanelSyncDelete(string levelId, bool isCall, double price)
{
   if(!InpPanelSyncEnabled) return;
   string rid = StringTrimLeft(StringTrimRight(InpLevelsApiRobotId));
   if(StringLen(rid) == 0) rid = "robot";
   string dir = (isCall ? "call" : "put");
   int d = (int)MarketInfo(_Symbol, MODE_DIGITS);
   if(d <= 0) d = Digits;
   string json = "{\"robot_id\":\"" + rid + "\",\"source\":\"mt4\",\"symbol\":\"" + _Symbol + "\",\"event\":\"delete\",\"level\":{";
   json += "\"level_id\":\"" + levelId + "\",\"direction\":\"" + dir + "\"";
   if(price > 0.0) json += ",\"price\":" + DoubleToString(price, d);
   json += "}}";
   _PanelSyncPost(InpPanelSyncEventsUrl, json);
}

void _PanelSyncSnapshot()
{
   if(!InpPanelSyncEnabled) return;
   string rid = StringTrimLeft(StringTrimRight(InpLevelsApiRobotId));
   if(StringLen(rid) == 0) rid = "robot";
   string tf = _GetSignalTimeframe();
   int d = (int)MarketInfo(_Symbol, MODE_DIGITS);
   if(d <= 0) d = Digits;

   string json = "{\"robot_id\":\"" + rid + "\",\"source\":\"mt4\",\"symbol\":\"" + _Symbol + "\",\"timeframe\":\"" + tf + "\",\"levels\":[";
   bool first = true;
   for(int i=0; i<ArraySize(g_callLevels); i++)
   {
      string lid = (i < ArraySize(g_callLevelIds) ? g_callLevelIds[i] : "");
      if(StringLen(lid) == 0) continue;
      if(!first) json += ",";
      first = false;
      bool armed = true;
      if(i < ArraySize(g_callArmed)) armed = g_callArmed[i];
      json += "{\"level_id\":\"" + lid + "\",\"direction\":\"call\",\"price\":" + DoubleToString(g_callLevels[i], d);
      json += ",\"armed\":" + (armed ? "true" : "false") + ",\"enabled\":true}";
   }
   for(int j=0; j<ArraySize(g_putLevels); j++)
   {
      string lid2 = (j < ArraySize(g_putLevelIds) ? g_putLevelIds[j] : "");
      if(StringLen(lid2) == 0) continue;
      if(!first) json += ",";
      first = false;
      bool armed2 = true;
      if(j < ArraySize(g_putArmed)) armed2 = g_putArmed[j];
      json += "{\"level_id\":\"" + lid2 + "\",\"direction\":\"put\",\"price\":" + DoubleToString(g_putLevels[j], d);
      json += ",\"armed\":" + (armed2 ? "true" : "false") + ",\"enabled\":true}";
   }
   json += "]}";
   _PanelSyncPost(InpPanelSyncSnapshotUrl, json);
}

void _NotifySignal(string symbol, string direction, string timeframe)
{
   string dirUp = _ToUpper(StringTrimLeft(StringTrimRight(direction)));
   int digits = (int)MarketInfo(symbol, MODE_DIGITS);
   if(digits <= 0) digits = Digits;

   double price = 0.0;
   if(dirUp == "CALL")
   {
      price = MarketInfo(symbol, MODE_ASK);
      if(price <= 0) price = Ask;
   }
   else
   {
      price = MarketInfo(symbol, MODE_BID);
      if(price <= 0) price = Bid;
   }

   string msg = "SINAL " + dirUp + " " + symbol + " " + timeframe + " preco=" + DoubleToString(price, digits);

   if(InpEnableSignalSound)
   {
      string snd = StringTrimLeft(StringTrimRight(InpSignalSoundFile));
      if(StringLen(snd) == 0) snd = "alert.wav";
      PlaySound(snd);
   }

   if(InpEnableSignalAlert) Alert(msg);
}

void _NotifyArmSignal(string symbol, string direction, string timeframe, double levelPrice, double armDistancePoints)
{
   if(!InpEnableSignalAlert) return;

   string dirUp = _ToUpper(StringTrimLeft(StringTrimRight(direction)));
   int digits = (int)MarketInfo(symbol, MODE_DIGITS);
   if(digits <= 0) digits = Digits;

   double price = 0.0;
   if(dirUp == "CALL")
   {
      price = MarketInfo(symbol, MODE_ASK);
      if(price <= 0) price = Ask;
   }
   else
   {
      price = MarketInfo(symbol, MODE_BID);
      if(price <= 0) price = Bid;
   }

   string msg = "ARM " + dirUp + " " + symbol + " " + timeframe + " preco=" + DoubleToString(price, digits);
   if(levelPrice > 0.0)
      msg += " nivel=" + DoubleToString(levelPrice, digits);
   if(armDistancePoints > 0.0)
      msg += " dist=" + DoubleToString(armDistancePoints, 0) + "pts";

   Alert(msg);
}

bool _SendCloudSignalResult(string symbol, string direction, string timeframe, datetime signalTs, string signalKey, string resultValue, double profitEstimate, double closePrice, datetime resolvedTs, string fonte)
{
   string sym = _NormalizeSymbol(symbol);
   string dirRaw = StringTrimLeft(StringTrimRight(direction));
   string dir = _NormalizeDirection(direction);
   if(dir == "unknown")
      dir = _ResolveDirectionFromSignalKey(signalKey);
   if(dir == "unknown")
   {
      string pendingSym = _NormalizeSymbol(g_cyclePendingSymbol);
      if(pendingSym == sym && g_cyclePendingSignalTs == signalTs)
         dir = (g_cyclePendingIsCall ? "call" : "put");
   }
   string tf = _NormalizeTf(timeframe);
   if(StringLen(tf) == 0) tf = _GetTimeframeString();
   string resultNorm = _ToLower(StringTrimLeft(StringTrimRight(resultValue)));
   if(resultNorm != "win" && resultNorm != "loss" && resultNorm != "draw" && resultNorm != "unknown")
      resultNorm = "unknown";
   if(StringLen(signalKey) == 0 || signalTs <= 0)
   {
      Print("Resultado nao enviado: signal_key/timestamp original ausente para ", sym, " ", dir);
      return(false);
   }
   if(_WasSignalResultSent(signalKey, resultNorm))
   {
      if(InpVerboseSignals) Print("Resultado duplicado ignorado signal_key=", signalKey, " result=", resultNorm);
      return(true);
   }

    if(InpVerboseSignals)
      Print("Resultado resolve direction: raw='", dirRaw, "' resolved='", dir, "' signal_key='", signalKey,
            "' pending_sym='", g_cyclePendingSymbol, "' pending_is_call=", (g_cyclePendingIsCall ? "true" : "false"),
            " pending_ts=", IntegerToString((int)g_cyclePendingSignalTs));

   if(dir == "unknown")
   {
      Print("Resultado nao enviado: direction invalida raw='", dirRaw, "' signal_key='", signalKey,
            "' symbol='", sym, "' tf='", tf, "' result='", resultNorm, "'");
      return(false);
   }

   int d = (int)MarketInfo(symbol, MODE_DIGITS);
   if(d <= 0) d = Digits;

   string json = "{";
   if(StringLen(StringTrimLeft(StringTrimRight(InpLevelsApiRobotId))) > 0)
      json += "\"robot_id\":\"" + InpLevelsApiRobotId + "\",";
   json += "\"symbol\":\"" + sym + "\"";
   json += ",\"direction\":\"" + dir + "\"";
   json += ",\"timeframe\":\"" + tf + "\"";
   json += ",\"timestamp\":" + IntegerToString((int)signalTs);
   json += ",\"event\":\"signal_result\"";
   json += ",\"signal_key\":\"" + signalKey + "\"";
   json += ",\"result\":\"" + resultNorm + "\"";
   json += ",\"profit_estimate\":" + DoubleToString(profitEstimate, 2);
   json += ",\"close_price\":" + DoubleToString(closePrice, d);
   json += ",\"resolved_ts\":" + IntegerToString((int)resolvedTs);
   json += ",\"fonte\":\"" + fonte + "\"";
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

bool _SendCloudSignalActionImplIdFonte(string symbol, string direction, string timeframe, double levelPrice, int levelIndex, string levelId, string fonteOverride, string actionValue, bool notifyUser, datetime signalTs, string signalKey, bool levelDisarmed, double armDistancePoints)
{
   string sym = _NormalizeSymbol(symbol);
   string dirRaw = StringTrimLeft(StringTrimRight(direction));
   string dir = _ResolveSignalDirection(direction, levelId);
   string tf = _NormalizeTf(timeframe);
   if(StringLen(tf) == 0) tf = _GetTimeframeString();
   string fonte = _ResolveSignalFonte(fonteOverride);
   string action = _ToLower(StringTrimLeft(StringTrimRight(actionValue)));
   if(StringLen(action) == 0) action = "execute";
   if(signalTs <= 0) signalTs = TimeCurrent();
   if(StringLen(signalKey) == 0) signalKey = _BuildSignalKey(sym, dir, tf, signalTs, levelId, levelIndex, levelPrice);

   if(dir == "unknown")
   {
      Print("Sinal nao enviado: direction invalida raw='", dirRaw, "' levelId='", levelId, "' symbol='", sym, "' tf='", tf,
            "' state=", _SkipCycleStateLabel(_SkipCycleGetState()),
            " pending=", (g_cyclePendingActive ? "true" : "false"));
      return(false);
   }

   if(InpVerboseSignals)
   {
      Print("Sinal resolve direction: raw='", dirRaw, "' resolved='", dir, "' levelId='", levelId,
            "' state=", _SkipCycleStateLabel(_SkipCycleGetState()),
            " pending=", (g_cyclePendingActive ? "true" : "false"));
   }

   string json = "{";
   if(StringLen(StringTrimLeft(StringTrimRight(InpLevelsApiRobotId))) > 0)
      json += "\"robot_id\":\"" + InpLevelsApiRobotId + "\",";
   json += "\"symbol\":\"" + sym + "\"";
   json += ",\"direction\":\"" + dir + "\"";
   json += ",\"timeframe\":\"" + tf + "\"";
   json += ",\"timestamp\":" + IntegerToString((int)signalTs);
   json += ",\"action\":\"" + action + "\"";
   json += ",\"fonte\":\"" + fonte + "\"";
   json += ",\"source\":\"metatrader\"";
   json += ",\"event\":\"signal\"";
   json += ",\"signal_key\":\"" + signalKey + "\"";
   if(levelPrice > 0.0)
   {
      int d = (int)MarketInfo(symbol, MODE_DIGITS);
      if(d <= 0) d = Digits;
      json += ",\"level_price\":" + DoubleToString(levelPrice, d);
   }
   if(levelIndex >= 0)
      json += ",\"level_index\":" + IntegerToString(levelIndex);
   if(StringLen(StringTrimLeft(StringTrimRight(levelId))) > 0)
      json += ",\"level_id\":\"" + levelId + "\"";
   json += ",\"level_disarmed\":" + (levelDisarmed ? "true" : "false");
   if(action == "arm" && armDistancePoints > 0.0)
      json += ",\"arm_distance_points\":" + DoubleToString(armDistancePoints, 0);
   json += "}";

   string response = "";
   int status = 0;
   bool ok = _PostSignalJson(json, "Sinal", response, status);
   if(ok)
   {
      if(action == "arm")
      {
         Print("Sinal ARM enviado (", sym, " ", dir, ") fonte=", fonte, " signal_key=", signalKey, " arm_distance_points=", DoubleToString(armDistancePoints, 0));
         _NotifyArmSignal(sym, dir, tf, levelPrice, armDistancePoints);
      }
      else
      {
         Print("Sinal enviado (", sym, " ", dir, ") fonte=", fonte, " signal_key=", signalKey);
         if(notifyUser)
            _NotifySignal(sym, dir, tf);
      }
   }
   return(ok);
}

bool _SendCloudSignalImplIdFonte(string symbol, string direction, string timeframe, double levelPrice, int levelIndex, string levelId, string fonteOverride, bool notifyUser, datetime signalTs, string signalKey)
{
   return(_SendCloudSignalActionImplIdFonte(symbol, direction, timeframe, levelPrice, levelIndex, levelId, fonteOverride, "execute", notifyUser, signalTs, signalKey, true, 0.0));
}

void _SendCloudSignalImplId(string symbol, string direction, string timeframe, double levelPrice, int levelIndex, string levelId)
{
   string fonte = StringTrimLeft(StringTrimRight(InpSignalFonte));
   datetime signalTs = TimeCurrent();
   string signalKey = _BuildSignalKey(symbol, direction, timeframe, signalTs, levelId, levelIndex, levelPrice);
   _SendCloudSignalImplIdFonte(symbol, direction, timeframe, levelPrice, levelIndex, levelId, fonte, true, signalTs, signalKey);
}

void _SendCloudSignalConfiguredFonte(string symbol, string direction, string timeframe, double levelPrice, int levelIndex, string levelId, bool sendPrimary, datetime signalTs, string signalKey)
{
   string fontePrimary = _ResolveSignalFonte(InpSignalFonte);
   if(sendPrimary)
   {
      _SendCloudSignalImplIdFonte(symbol, direction, timeframe, levelPrice, levelIndex, levelId, fontePrimary, true, signalTs, signalKey);
   }
}

bool _SendCloudSignalArmConfiguredFonte(string symbol, string direction, string timeframe, double levelPrice, int levelIndex, string levelId, datetime signalTs, string signalKey)
{
   string fontePrimary = _ResolveSignalFonte(InpSignalFonte);
   return(_SendCloudSignalActionImplIdFonte(symbol, direction, timeframe, levelPrice, levelIndex, levelId, fontePrimary, "arm", false, signalTs, signalKey, false, InpArmDistancePoints));
}

void _SendCloudSignalImpl(string symbol, string direction, string timeframe, double levelPrice, int levelIndex)
{
   _SendCloudSignalImplId(symbol, direction, timeframe, levelPrice, levelIndex, "");
}

void SendCloudSignal(string symbol, string direction, string timeframe)
{
   _SendCloudSignalImplId(symbol, direction, timeframe, 0.0, -1, "");
}

void SendCloudSignalWithLevel(string symbol, string direction, string timeframe, double levelPrice, int levelIndex)
{
   _SendCloudSignalImplId(symbol, direction, timeframe, levelPrice, levelIndex, "");
}

void SendCloudSignalWithLevelId(string symbol, string direction, string timeframe, double levelPrice, int levelIndex, string levelId)
{
   _SendCloudSignalImplId(symbol, direction, timeframe, levelPrice, levelIndex, levelId);
}
