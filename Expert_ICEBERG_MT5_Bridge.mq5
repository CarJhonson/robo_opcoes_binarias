#property copyright "Copyright 2026, GC Softwares"
#property link      "https://gcsoftwares.com"
#property version   "1.00"
#property strict

input string InpApiUrl = "https://gcsoftwares.com/api/signals";
input string InpBearerToken = "";
input string InpRobotId = "demo";
input string InpIndicatorName = "CEREBRO_IA_V23_ONLINE";
input int    InpSignalBufferCall = 0;
input int    InpSignalBufferPut = 1;
input int    InpConfidenceBuffer = 2;
input double InpMinConfidencePercent = 98.0;
input bool   InpAutoScaleConfidenceFraction = true;
input double InpMinSignalBufferAbsValue = 0.00001;
input bool   InpScanCurrentBar = true;
input bool   InpScanPreviousBar = true;
input int    InpBarsToScan = 2;
input int    InpCooldownSeconds = 20;
input int    InpPollSeconds = 1;
input string InpSignalFonte = "iceberg_mt5";
input bool   InpEnableSignalAlert = true;
input bool   InpEnableSignalSound = true;
input string InpSignalSoundFile = "alert.wav";
input bool   InpVerboseSignals = false;
input bool   InpShowDebugPanel = false;
input int    InpPanelCorner = 1;
input int    InpPanelX = 16;
input int    InpPanelY = 16;
input bool   InpDebugScanBuffersEnabled = true;
input int    InpDebugScanBufferStart = 0;
input int    InpDebugScanBufferCount = 12;
input int    InpDebugScanShift = 0;
input bool   InpBufferLogToFile = true;
input string InpBufferLogFileName = "iceberg_buffer_dump.csv";
input int    InpBufferLogBufferStart = 0;
input int    InpBufferLogBufferCount = 80;
input int    InpBufferLogMaxShift = 2;
input bool   InpBufferLogOnlyWhenChanged = true;
input bool   InpBufferLogUseCommonFolder = true;
input bool   InpObjectScanEnabled = true;
input bool   InpObjectLogToFile = true;
input string InpObjectLogFileName = "iceberg_object_dump.csv";
input bool   InpObjectLogOnlyWhenChanged = true;
input bool   InpObjectLogUseCommonFolder = true;
input int    InpObjectScanMaxObjects = 160;
input string InpObjectFilter = "ICEBERG|ABSORCAO|COMPRA|VENDA|CONF|MAESTRO|CEREBRO";
input bool   InpObjectPrintMatches = false;
input bool   InpUseObjectSignalDetection = true;
input bool   InpObjectDumpFullScan = false;
input bool   InpUseObjectColorDirection = true;
input int    InpColorMinChannel = 120;
input int    InpColorDominanceThreshold = 35;
input int    InpObjectNearbyColorRadiusX = 220;
input int    InpObjectNearbyColorRadiusY = 80;

int      g_indicatorHandle = INVALID_HANDLE;
datetime g_lastCallBarSent = 0;
datetime g_lastPutBarSent = 0;
datetime g_lastCallSentAt = 0;
datetime g_lastPutSentAt = 0;
double   g_dbgBuyVals[3];
double   g_dbgSellVals[3];
double   g_dbgConfVals[3];
bool     g_dbgBuyOk[3];
bool     g_dbgSellOk[3];
bool     g_dbgConfOk[3];
datetime g_dbgBarTimes[3];
string   g_dbgLastStatus = "inicializando";
string   g_dbgLastSignal = "-";
string   g_dbgScanLines[20];
string   g_lastBufferDumpSignature = "";
string   g_lastObjectDumpSignature = "";
bool     g_bufferDumpHeaderWritten = false;
bool     g_objectDumpHeaderWritten = false;
string   g_dbgLastObject = "-";

string _UiName(string suffix)
{
   return("GC_ICEBERG_UI_" + suffix);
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

string _FormatDbgValue(bool ok, double value, int digits)
{
   if(!ok)
      return("n/a");
   if(value == EMPTY_VALUE)
      return("EMPTY");
   return(DoubleToString(value, digits));
}

string _FormatDbgShiftLine(int shift)
{
   string barTxt = "-";
   if(shift >= 0 && shift < 3 && g_dbgBarTimes[shift] > 0)
      barTxt = TimeToString(g_dbgBarTimes[shift], TIME_DATE|TIME_MINUTES|TIME_SECONDS);

   return(
      "shift " + IntegerToString(shift)
      + "  bar=" + barTxt
      + "  buy=" + _FormatDbgValue(g_dbgBuyOk[shift], g_dbgBuyVals[shift], 6)
      + "  sell=" + _FormatDbgValue(g_dbgSellOk[shift], g_dbgSellVals[shift], 6)
      + "  conf=" + _FormatDbgValue(g_dbgConfOk[shift], g_dbgConfVals[shift], 2)
   );
}

void _ResetDebugState()
{
   for(int i = 0; i < 3; i++)
   {
      g_dbgBuyVals[i] = EMPTY_VALUE;
      g_dbgSellVals[i] = EMPTY_VALUE;
      g_dbgConfVals[i] = EMPTY_VALUE;
      g_dbgBuyOk[i] = false;
      g_dbgSellOk[i] = false;
      g_dbgConfOk[i] = false;
      g_dbgBarTimes[i] = 0;
   }
   for(int j = 0; j < 20; j++)
      g_dbgScanLines[j] = "";
   g_dbgLastObject = "-";
}

void _ResetDebugScanLines()
{
   for(int i = 0; i < 20; i++)
      g_dbgScanLines[i] = "";
}

void _ScanDebugBuffers()
{
   _ResetDebugScanLines();
   if(!InpDebugScanBuffersEnabled || g_indicatorHandle == INVALID_HANDLE)
      return;

   int start = InpDebugScanBufferStart;
   if(start < 0) start = 0;
   int count = InpDebugScanBufferCount;
   if(count < 1) count = 1;
   int shift = InpDebugScanShift;
   if(shift < 0) shift = 0;

   int line = 0;
   for(int bufferIndex = start; bufferIndex < (start + count) && line < 20; bufferIndex++)
   {
      double value = EMPTY_VALUE;
      bool ok = _ReadBufferValue(bufferIndex, shift, value);
      string txt = "buf " + IntegerToString(bufferIndex) + " = ";
      if(!ok)
         txt += "n/a";
      else if(value == EMPTY_VALUE)
         txt += "EMPTY";
      else
         txt += DoubleToString(value, 6);
      g_dbgScanLines[line] = txt;
      line++;
   }
}

string _SafeFileName(string s)
{
   string t = _Trim(s);
   if(StringLen(t) == 0)
      t = "iceberg_buffer_dump.csv";
   StringReplace(t, "\\", "_");
   StringReplace(t, "/", "_");
   StringReplace(t, ":", "_");
   StringReplace(t, "*", "_");
   StringReplace(t, "?", "_");
   StringReplace(t, "\"", "_");
   StringReplace(t, "<", "_");
   StringReplace(t, ">", "_");
   StringReplace(t, "|", "_");
   return(t);
}

string _GetLogFullPath(string rawFileName, bool useCommonFolder)
{
   string fileName = _SafeFileName(rawFileName);
   string basePath = "";
   if(useCommonFolder)
      basePath = TerminalInfoString(TERMINAL_COMMONDATA_PATH) + "\\Files\\";
   else
      basePath = TerminalInfoString(TERMINAL_DATA_PATH) + "\\MQL5\\Files\\";
   return(basePath + fileName);
}

string _GetBufferDumpFullPath()
{
   return(_GetLogFullPath(InpBufferLogFileName, InpBufferLogUseCommonFolder));
}

string _GetObjectDumpFullPath()
{
   return(_GetLogFullPath(InpObjectLogFileName, InpObjectLogUseCommonFolder));
}

string _FormatDumpValue(bool ok, double value)
{
   if(!ok)
      return("n/a");
   if(value == EMPTY_VALUE)
      return("EMPTY");
   return(DoubleToString(value, 6));
}

string _SanitizeLogValue(string s)
{
   string t = s;
   StringReplace(t, "\r", " ");
   StringReplace(t, "\n", " ");
   StringReplace(t, ";", ",");
   StringReplace(t, "\t", " ");
   return(_Trim(t));
}

string _NormalizeObjectSearchText(string s)
{
   string t = _ToUpper(_SanitizeLogValue(s));
   StringReplace(t, "[", " ");
   StringReplace(t, "]", " ");
   StringReplace(t, "(", " ");
   StringReplace(t, ")", " ");
   StringReplace(t, "_", " ");
   StringReplace(t, "-", " ");
   StringReplace(t, "|", " ");
   StringReplace(t, ",", " ");
   return(_Trim(t));
}

bool _TryExtractPercent(string s, double &outPercent)
{
   outPercent = 0.0;
   string t = _SanitizeLogValue(s);
   int pctPos = StringFind(t, "%");
   if(pctPos < 1)
      return(false);

   string digits = "";
   for(int i = pctPos - 1; i >= 0; i--)
   {
      string ch = StringSubstr(t, i, 1);
      if((ch >= "0" && ch <= "9") || ch == "." || ch == ",")
         digits = ch + digits;
      else if(StringLen(digits) > 0)
         break;
   }

   digits = _Trim(digits);
   if(StringLen(digits) == 0)
      return(false);

   StringReplace(digits, ",", ".");
   outPercent = StringToDouble(digits);
   return(outPercent > 0.0);
}

string _ObjectTypeToString(int objType)
{
   switch(objType)
   {
      case OBJ_LABEL:           return("LABEL");
      case OBJ_TEXT:            return("TEXT");
      case OBJ_BUTTON:          return("BUTTON");
      case OBJ_EDIT:            return("EDIT");
      case OBJ_RECTANGLE_LABEL: return("RECT_LABEL");
      case OBJ_BITMAP_LABEL:    return("BITMAP_LABEL");
      case OBJ_BITMAP:          return("BITMAP");
      case OBJ_ARROW:           return("ARROW");
      case OBJ_HLINE:           return("HLINE");
      case OBJ_VLINE:           return("VLINE");
      case OBJ_TREND:           return("TREND");
      case OBJ_RECTANGLE:       return("RECTANGLE");
      case OBJ_CHANNEL:         return("CHANNEL");
   }
   return("TYPE_" + IntegerToString(objType));
}

string _ColorToHex(color c)
{
   int v = (int)c;
   if(v < 0)
      v = 0;
   return("#" + _ToHex2((v >> 16) & 255) + _ToHex2((v >> 8) & 255) + _ToHex2(v & 255));
}

int _ColorRed(color c)
{
   int v = (int)c;
   if(v < 0)
      v = 0;
   return(v & 255);
}

int _ColorGreen(color c)
{
   int v = (int)c;
   if(v < 0)
      v = 0;
   return((v >> 8) & 255);
}

int _ColorBlue(color c)
{
   int v = (int)c;
   if(v < 0)
      v = 0;
   return((v >> 16) & 255);
}

bool _IsLikelyNoiseObject(string name, string text)
{
   string s = _ToUpper(name + " " + text);
   if(StringFind(s, "VOL_") >= 0) return(true);
   if(StringFind(s, "HEATMAP") >= 0) return(true);
   if(StringFind(s, "GC_ICEBERG_UI_") >= 0) return(true);
   return(false);
}

int _GreenScore(color c)
{
   int r = _ColorRed(c);
   int g = _ColorGreen(c);
   int b = _ColorBlue(c);
   if(g < InpColorMinChannel)
      return(-1);
   int dominance = g - MathMax(r, b);
   if(dominance < InpColorDominanceThreshold)
      return(-1);
   return(dominance + (g / 4));
}

int _RedScore(color c)
{
   int r = _ColorRed(c);
   int g = _ColorGreen(c);
   int b = _ColorBlue(c);
   if(r < InpColorMinChannel)
      return(-1);
   int dominance = r - MathMax(g, b);
   if(dominance < InpColorDominanceThreshold)
      return(-1);
   return(dominance + (r / 4));
}

string _BuildObjectDumpEntry(string name, string text, string tooltip)
{
   int objType = (int)ObjectGetInteger(0, name, OBJPROP_TYPE);
   int x = (int)ObjectGetInteger(0, name, OBJPROP_XDISTANCE);
   int y = (int)ObjectGetInteger(0, name, OBJPROP_YDISTANCE);
   int w = (int)ObjectGetInteger(0, name, OBJPROP_XSIZE);
   int h = (int)ObjectGetInteger(0, name, OBJPROP_YSIZE);
   color fg = (color)ObjectGetInteger(0, name, OBJPROP_COLOR);
   color bg = (color)ObjectGetInteger(0, name, OBJPROP_BGCOLOR);
   return(_ObjectTypeToString(objType)
          + "|" + _SanitizeLogValue(name)
          + "|" + text
          + "|" + tooltip
          + "|fg=" + _ColorToHex(fg)
          + "|bg=" + _ColorToHex(bg)
          + "|x=" + IntegerToString(x)
          + "|y=" + IntegerToString(y)
          + "|w=" + IntegerToString(w)
          + "|h=" + IntegerToString(h));
}

string _BuildColorScoreEntry(string name, string text, string tooltip, int greenScore, int redScore)
{
   int objType = (int)ObjectGetInteger(0, name, OBJPROP_TYPE);
   color fg = (color)ObjectGetInteger(0, name, OBJPROP_COLOR);
   color bg = (color)ObjectGetInteger(0, name, OBJPROP_BGCOLOR);
   return(_ObjectTypeToString(objType)
          + "|" + _SanitizeLogValue(name)
          + "|" + text
          + "|" + tooltip
          + "|fg=" + _ColorToHex(fg)
          + "|bg=" + _ColorToHex(bg)
          + "|gScore=" + IntegerToString(greenScore)
          + "|rScore=" + IntegerToString(redScore));
}

bool _TryGetObjectRect(string name, int &x, int &y, int &w, int &h)
{
   if(ObjectFind(0, name) < 0)
      return(false);
   x = (int)ObjectGetInteger(0, name, OBJPROP_XDISTANCE);
   y = (int)ObjectGetInteger(0, name, OBJPROP_YDISTANCE);
   w = (int)ObjectGetInteger(0, name, OBJPROP_XSIZE);
   h = (int)ObjectGetInteger(0, name, OBJPROP_YSIZE);
   return(true);
}

bool _TryGetIcebergReferenceRect(int &x, int &y, int &w, int &h)
{
   if(_TryGetObjectRect("ICEBERG_Zone", x, y, w, h))
      return(true);
   if(_TryGetObjectRect("ICEBERG_Lbl", x, y, w, h))
      return(true);
   return(false);
}

bool _IsObjectNearRect(string name, int refX, int refY, int refW, int refH)
{
   int x = (int)ObjectGetInteger(0, name, OBJPROP_XDISTANCE);
   int y = (int)ObjectGetInteger(0, name, OBJPROP_YDISTANCE);
   int w = (int)ObjectGetInteger(0, name, OBJPROP_XSIZE);
   int h = (int)ObjectGetInteger(0, name, OBJPROP_YSIZE);

   int objCx = x + (w / 2);
   int objCy = y + (h / 2);
   int refCx = refX + (refW / 2);
   int refCy = refY + (refH / 2);

   return(MathAbs(objCx - refCx) <= InpObjectNearbyColorRadiusX
          && MathAbs(objCy - refCy) <= InpObjectNearbyColorRadiusY);
}

bool _HasStrongDirectionalColor(color fg, color bg)
{
   if(_GreenScore(fg) >= 0 || _GreenScore(bg) >= 0)
      return(true);
   if(_RedScore(fg) >= 0 || _RedScore(bg) >= 0)
      return(true);
   return(false);
}

bool _ObjectMatchesFilter(string name, string text, string tooltip)
{
   if(StringFind(name, "GC_ICEBERG_UI_") == 0)
      return(false);

   if(InpObjectDumpFullScan)
      return(true);

   string haystack = _ToUpper(name + " " + text + " " + tooltip);
   string filter = _Trim(InpObjectFilter);
   if(StringLen(filter) == 0)
      return(StringLen(_Trim(text)) > 0 || StringLen(_Trim(tooltip)) > 0);

   string parts[];
   int separator = StringGetCharacter("|", 0);
   int count = StringSplit(filter, separator, parts);
   for(int i = 0; i < count; i++)
   {
      string token = _ToUpper(_Trim(parts[i]));
      if(StringLen(token) == 0)
         continue;
      if(StringFind(haystack, token) >= 0)
         return(true);
   }
   return(false);
}

void _AppendObjectDumpLog()
{
   if(!InpObjectScanEnabled || !InpObjectLogToFile)
      return;

   int total = ObjectsTotal(0);
   if(total < 0)
      total = 0;

   int maxObjects = InpObjectScanMaxObjects;
   if(maxObjects < 1)
      maxObjects = 1;

    int refX = 0, refY = 0, refW = 0, refH = 0;
    bool haveRefRect = _TryGetIcebergReferenceRect(refX, refY, refW, refH);

   string signature = "total=" + IntegerToString(total);
   string line = TimeToString(TimeCurrent(), TIME_DATE|TIME_SECONDS)
               + ";chart_symbol=" + _Symbol
               + ";chart_tf=" + _GetTimeframeString()
               + ";indicator=" + InpIndicatorName;
   if(haveRefRect)
      line += ";iceberg_ref=x=" + IntegerToString(refX) + ",y=" + IntegerToString(refY) + ",w=" + IntegerToString(refW) + ",h=" + IntegerToString(refH);
   if(!haveRefRect)
      line += ";iceberg_ref=not_found";
   line += ";objects_total=" + IntegerToString(total);

   int relevantCount = 0;
   string firstRelevant = "-";
   string iceberg1 = "";
   string iceberg2 = "";
   int bestGreenScore = -1;
   int bestRedScore = -1;
   string bestGreenEntry = "";
   string bestRedEntry = "";
   int scanned = 0;
   for(int i = total - 1; i >= 0 && scanned < maxObjects; i--)
   {
      string name = ObjectName(0, i);
      if(StringLen(name) == 0)
         continue;
      scanned++;

      string text = _SanitizeLogValue(ObjectGetString(0, name, OBJPROP_TEXT));
      string tooltip = _SanitizeLogValue(ObjectGetString(0, name, OBJPROP_TOOLTIP));
      string search = _NormalizeObjectSearchText(name + " " + text + " " + tooltip);
      bool isIceberg = (StringFind(search, "ICEBERG") >= 0);
      if(isIceberg)
      {
         string objLine = _BuildObjectDumpEntry(name, text, tooltip);
         if(iceberg1 == "")
            iceberg1 = objLine;
         else if(iceberg2 == "")
            iceberg2 = objLine;
      }

      if(!haveRefRect)
         continue;

      if(_IsLikelyNoiseObject(name, text))
         continue;

      color fg = (color)ObjectGetInteger(0, name, OBJPROP_COLOR);
      color bg = (color)ObjectGetInteger(0, name, OBJPROP_BGCOLOR);
      if(haveRefRect && !_IsObjectNearRect(name, refX, refY, refW, refH))
         continue;
      if(!_HasStrongDirectionalColor(fg, bg))
         continue;

      int greenScore = MathMax(_GreenScore(fg), _GreenScore(bg));
      int redScore = MathMax(_RedScore(fg), _RedScore(bg));

      string colorEntry = _BuildColorScoreEntry(name, text, tooltip, greenScore, redScore);
      if(greenScore > bestGreenScore)
      {
         bestGreenScore = greenScore;
         bestGreenEntry = colorEntry;
      }
      if(redScore > bestRedScore)
      {
         bestRedScore = redScore;
         bestRedEntry = colorEntry;
      }
   }

   if(iceberg1 == "" && iceberg2 == "")
      return;

   if(iceberg1 != "")
   {
      relevantCount++;
      firstRelevant = iceberg1;
      signature += "|iceberg1=" + iceberg1;
      line += ";obj" + IntegerToString(relevantCount) + "=" + iceberg1;
   }
   if(iceberg2 != "")
   {
      relevantCount++;
      if(firstRelevant == "-")
         firstRelevant = iceberg2;
      signature += "|iceberg2=" + iceberg2;
      line += ";obj" + IntegerToString(relevantCount) + "=" + iceberg2;
   }
   if(haveRefRect && bestGreenEntry != "")
   {
      relevantCount++;
      if(firstRelevant == "-")
         firstRelevant = bestGreenEntry;
      signature += "|bestGreen=" + bestGreenEntry;
      line += ";obj" + IntegerToString(relevantCount) + "=BEST_GREEN|" + bestGreenEntry;
   }
   if(haveRefRect && bestRedEntry != "")
   {
      relevantCount++;
      if(firstRelevant == "-")
         firstRelevant = bestRedEntry;
      signature += "|bestRed=" + bestRedEntry;
      line += ";obj" + IntegerToString(relevantCount) + "=BEST_RED|" + bestRedEntry;
   }

   line += ";relevant_count=" + IntegerToString(relevantCount);
   g_dbgLastObject = firstRelevant;

   if(InpObjectLogOnlyWhenChanged && signature == g_lastObjectDumpSignature)
      return;
   g_lastObjectDumpSignature = signature;

   string fileName = _SafeFileName(InpObjectLogFileName);
   string fullPath = _GetObjectDumpFullPath();
   int openFlags = FILE_READ | FILE_WRITE | FILE_TXT | FILE_ANSI | FILE_SHARE_READ;
   if(InpObjectLogUseCommonFolder)
      openFlags |= FILE_COMMON;

   ResetLastError();
   int fh = FileOpen(fileName, openFlags);
   if(fh == INVALID_HANDLE)
   {
      Print("ICEBERG objetos: falha ao abrir arquivo ", fullPath, " err=", GetLastError());
      g_dbgLastStatus = "falha obj err=" + IntegerToString(GetLastError());
      return;
   }

   if(!g_objectDumpHeaderWritten && FileSize(fh) == 0)
   {
      FileWriteString(fh, "timestamp;chart_symbol;chart_tf;indicator;objects_total;relevant_count;objects...\r\n");
      g_objectDumpHeaderWritten = true;
   }
   else if(FileSize(fh) > 0)
   {
      g_objectDumpHeaderWritten = true;
   }

   FileSeek(fh, 0, SEEK_END);
   FileWriteString(fh, line + "\r\n");
   FileFlush(fh);
   FileClose(fh);

   if(InpObjectPrintMatches && relevantCount > 0)
      Print("ICEBERG objetos relevantes=", relevantCount, " arquivo=", fullPath, " primeiro=", firstRelevant);
}

bool _TryResolveIcebergFromObjects(string &direction, double &confidencePercent, string &objectSummary)
{
   direction = "";
   confidencePercent = 0.0;
   objectSummary = "";

   if(!InpObjectScanEnabled)
      return(false);

   int total = ObjectsTotal(0);
   if(total <= 0)
      return(false);

   int maxObjects = InpObjectScanMaxObjects;
   if(maxObjects < 1)
      maxObjects = 1;

   double bestConfidence = -1.0;
   string bestDirection = "";
   string bestSummary = "";
   int bestGreenScore = -1;
   int bestRedScore = -1;
   string bestGreenSummary = "";
   string bestRedSummary = "";
   int refX = 0, refY = 0, refW = 0, refH = 0;
   bool haveRefRect = _TryGetIcebergReferenceRect(refX, refY, refW, refH);

   int scanned = 0;
   for(int i = total - 1; i >= 0 && scanned < maxObjects; i--)
   {
      string name = ObjectName(0, i);
      if(StringLen(name) == 0)
         continue;
      scanned++;

      if(StringFind(name, "GC_ICEBERG_UI_") == 0)
         continue;

      string text = _SanitizeLogValue(ObjectGetString(0, name, OBJPROP_TEXT));
      string tooltip = _SanitizeLogValue(ObjectGetString(0, name, OBJPROP_TOOLTIP));
      string search = _NormalizeObjectSearchText(name + " " + text + " " + tooltip);
      string summary = _BuildObjectDumpEntry(name, text, tooltip);
      color fg = (color)ObjectGetInteger(0, name, OBJPROP_COLOR);
      color bg = (color)ObjectGetInteger(0, name, OBJPROP_BGCOLOR);

      if(haveRefRect && ! _IsLikelyNoiseObject(name, text))
      {
         if(!_IsObjectNearRect(name, refX, refY, refW, refH))
            continue;

         int greenScore = MathMax(_GreenScore(fg), _GreenScore(bg));
         if(greenScore > bestGreenScore)
         {
            bestGreenScore = greenScore;
            bestGreenSummary = summary;
         }

         int redScore = MathMax(_RedScore(fg), _RedScore(bg));
         if(redScore > bestRedScore)
         {
            bestRedScore = redScore;
            bestRedSummary = summary;
         }
      }

      if(StringFind(search, "ICEBERG") < 0)
         continue;

      string dir = "";
      if(StringFind(search, "ABSOR") >= 0 && StringFind(search, "COMPRA") >= 0)
         dir = "call";
      else if(StringFind(search, "ABSOR") >= 0 && StringFind(search, "VENDA") >= 0)
         dir = "put";

      double pct = 0.0;
      if(!_TryExtractPercent(text, pct))
         if(!_TryExtractPercent(tooltip, pct))
            _TryExtractPercent(search, pct);

      if(dir != "" && (bestDirection == "" || pct > bestConfidence))
      {
         bestDirection = dir;
         bestConfidence = pct;
         bestSummary = summary;
      }

      if(pct > bestConfidence)
      {
         bestConfidence = pct;
         if(bestSummary == "")
            bestSummary = summary;
      }
   }

   if(bestDirection == "" && InpUseObjectColorDirection && haveRefRect)
   {
      if(bestGreenScore >= 0 || bestRedScore >= 0)
      {
         if(bestGreenScore > bestRedScore)
         {
            bestDirection = "call";
            bestSummary = "color_fallback|" + bestGreenSummary;
         }
         else if(bestRedScore > bestGreenScore)
         {
            bestDirection = "put";
            bestSummary = "color_fallback|" + bestRedSummary;
         }
      }
   }

   if(bestDirection == "")
      return(false);

   direction = bestDirection;
   confidencePercent = bestConfidence;
   objectSummary = bestSummary;
   return(true);
}

void _WriteObjectDumpHeartbeat()
{
   if(!InpObjectScanEnabled || !InpObjectLogToFile)
      return;

   string fileName = _SafeFileName(InpObjectLogFileName);
   string fullPath = _GetObjectDumpFullPath();
   int openFlags = FILE_READ | FILE_WRITE | FILE_TXT | FILE_ANSI | FILE_SHARE_READ;
   if(InpObjectLogUseCommonFolder)
      openFlags |= FILE_COMMON;

   ResetLastError();
   int fh = FileOpen(fileName, openFlags);
   if(fh == INVALID_HANDLE)
   {
      Print("ICEBERG objetos heartbeat: falha ao abrir arquivo ", fullPath, " err=", GetLastError());
      g_dbgLastStatus = "heartbeat obj err=" + IntegerToString(GetLastError());
      return;
   }

   if(FileSize(fh) == 0)
   {
      FileWriteString(fh, "timestamp;chart_symbol;chart_tf;indicator;objects_total;relevant_count;objects...\r\n");
      g_objectDumpHeaderWritten = true;
   }
   else
   {
      g_objectDumpHeaderWritten = true;
   }

   FileSeek(fh, 0, SEEK_END);
   FileWriteString(fh,
                   TimeToString(TimeCurrent(), TIME_DATE|TIME_SECONDS)
                   + ";heartbeat=init;chart_symbol=" + _Symbol
                   + ";chart_tf=" + _GetTimeframeString()
                   + ";indicator=" + InpIndicatorName
                   + "\r\n");
   FileFlush(fh);
   FileClose(fh);

   Print("ICEBERG objetos heartbeat salvo em ", fullPath);
}

void _AppendBufferDumpLog()
{
   if(!InpBufferLogToFile || g_indicatorHandle == INVALID_HANDLE)
      return;

   int start = InpBufferLogBufferStart;
   if(start < 0) start = 0;
   int count = InpBufferLogBufferCount;
   if(count < 1) count = 1;
   int maxShift = InpBufferLogMaxShift;
   if(maxShift < 0) maxShift = 0;

   string tf = _GetTimeframeString();
   string line = TimeToString(TimeCurrent(), TIME_DATE|TIME_SECONDS)
               + ";chart_symbol=" + _Symbol
               + ";chart_tf=" + tf
               + ";indicator=" + InpIndicatorName
               + ";handle=" + IntegerToString(g_indicatorHandle);

   for(int shift = 0; shift <= maxShift; shift++)
   {
      datetime barTime = iTime(_Symbol, _Period, shift);
      line += ";shift" + IntegerToString(shift) + "_bar=";
      if(barTime > 0)
         line += TimeToString(barTime, TIME_DATE|TIME_MINUTES|TIME_SECONDS);
      else
         line += "n/a";

      for(int bufferIndex = start; bufferIndex < (start + count); bufferIndex++)
      {
         double value = EMPTY_VALUE;
         bool ok = _ReadBufferValue(bufferIndex, shift, value);
         line += ";b" + IntegerToString(bufferIndex) + "s" + IntegerToString(shift) + "=" + _FormatDumpValue(ok, value);
      }
   }

   if(InpBufferLogOnlyWhenChanged && line == g_lastBufferDumpSignature)
      return;
   g_lastBufferDumpSignature = line;

   string fileName = _SafeFileName(InpBufferLogFileName);
   string fullPath = _GetBufferDumpFullPath();
   int openFlags = FILE_READ | FILE_WRITE | FILE_TXT | FILE_ANSI | FILE_SHARE_READ;
   if(InpBufferLogUseCommonFolder)
      openFlags |= FILE_COMMON;

   ResetLastError();
   int fh = FileOpen(fileName, openFlags);
   if(fh == INVALID_HANDLE)
   {
      Print("ICEBERG dump: falha ao abrir arquivo ", fullPath, " err=", GetLastError());
      g_dbgLastStatus = "falha dump err=" + IntegerToString(GetLastError());
      return;
   }

   if(!g_bufferDumpHeaderWritten && FileSize(fh) == 0)
   {
      FileWriteString(fh, "timestamp;chart_symbol;chart_tf;indicator;handle;buffers...\r\n");
      g_bufferDumpHeaderWritten = true;
   }
   FileSeek(fh, 0, SEEK_END);
   FileWriteString(fh, line + "\r\n");
   FileFlush(fh);
   FileClose(fh);
   g_dbgLastStatus = "dump salvo em " + fullPath;
}

void _WriteBufferDumpHeartbeat()
{
   if(!InpBufferLogToFile)
      return;

   string fileName = _SafeFileName(InpBufferLogFileName);
   string fullPath = _GetBufferDumpFullPath();
   int openFlags = FILE_READ | FILE_WRITE | FILE_TXT | FILE_ANSI | FILE_SHARE_READ;
   if(InpBufferLogUseCommonFolder)
      openFlags |= FILE_COMMON;

   ResetLastError();
   int fh = FileOpen(fileName, openFlags);
   if(fh == INVALID_HANDLE)
   {
      Print("ICEBERG dump heartbeat: falha ao abrir arquivo ", fullPath, " err=", GetLastError());
      g_dbgLastStatus = "heartbeat dump err=" + IntegerToString(GetLastError());
      return;
   }

   if(FileSize(fh) == 0)
   {
      FileWriteString(fh, "timestamp;chart_symbol;chart_tf;indicator;handle;buffers...\r\n");
      g_bufferDumpHeaderWritten = true;
   }
   else
   {
      g_bufferDumpHeaderWritten = true;
   }

   FileSeek(fh, 0, SEEK_END);
   FileWriteString(fh,
                   TimeToString(TimeCurrent(), TIME_DATE|TIME_SECONDS)
                   + ";heartbeat=init;chart_symbol=" + _Symbol
                   + ";chart_tf=" + _GetTimeframeString()
                   + ";indicator=" + InpIndicatorName
                   + "\r\n");
   FileFlush(fh);
   FileClose(fh);

   Print("ICEBERG dump heartbeat salvo em ", fullPath);
   g_dbgLastStatus = "heartbeat dump ok " + fullPath;
}

void _CreateDebugPanel()
{
   return;

   _CreateRectLabel(_UiName("BG"), InpPanelX, InpPanelY, 500, 470, clrBlack);
   _CreateLabel(_UiName("TITLE"), "ICEBERG MT5 Bridge Debug", InpPanelX + 8, InpPanelY + 6, clrWhite, 10);
   _CreateLabel(_UiName("INFO"), "", InpPanelX + 8, InpPanelY + 24, clrGainsboro, 9);
   _CreateLabel(_UiName("S0"), "", InpPanelX + 8, InpPanelY + 46, clrAqua, 8);
   _CreateLabel(_UiName("S1"), "", InpPanelX + 8, InpPanelY + 62, clrAqua, 8);
   _CreateLabel(_UiName("S2"), "", InpPanelX + 8, InpPanelY + 78, clrAqua, 8);
   _CreateLabel(_UiName("SCANHDR"), "", InpPanelX + 8, InpPanelY + 98, clrOrange, 8);
   _CreateLabel(_UiName("SCAN0"), "", InpPanelX + 8, InpPanelY + 114, clrSilver, 8);
   _CreateLabel(_UiName("SCAN1"), "", InpPanelX + 8, InpPanelY + 130, clrSilver, 8);
   _CreateLabel(_UiName("SCAN2"), "", InpPanelX + 8, InpPanelY + 146, clrSilver, 8);
   _CreateLabel(_UiName("SCAN3"), "", InpPanelX + 8, InpPanelY + 162, clrSilver, 8);
   _CreateLabel(_UiName("SCAN4"), "", InpPanelX + 8, InpPanelY + 178, clrSilver, 8);
   _CreateLabel(_UiName("SCAN5"), "", InpPanelX + 8, InpPanelY + 194, clrSilver, 8);
   _CreateLabel(_UiName("SCAN6"), "", InpPanelX + 8, InpPanelY + 210, clrSilver, 8);
   _CreateLabel(_UiName("SCAN7"), "", InpPanelX + 8, InpPanelY + 226, clrSilver, 8);
   _CreateLabel(_UiName("SCAN8"), "", InpPanelX + 8, InpPanelY + 242, clrSilver, 8);
   _CreateLabel(_UiName("SCAN9"), "", InpPanelX + 8, InpPanelY + 258, clrSilver, 8);
   _CreateLabel(_UiName("SCAN10"), "", InpPanelX + 8, InpPanelY + 274, clrSilver, 8);
   _CreateLabel(_UiName("SCAN11"), "", InpPanelX + 8, InpPanelY + 290, clrSilver, 8);
   _CreateLabel(_UiName("SCAN12"), "", InpPanelX + 8, InpPanelY + 306, clrSilver, 8);
   _CreateLabel(_UiName("SCAN13"), "", InpPanelX + 8, InpPanelY + 322, clrSilver, 8);
   _CreateLabel(_UiName("SCAN14"), "", InpPanelX + 8, InpPanelY + 338, clrSilver, 8);
   _CreateLabel(_UiName("SCAN15"), "", InpPanelX + 8, InpPanelY + 354, clrSilver, 8);
   _CreateLabel(_UiName("SCAN16"), "", InpPanelX + 8, InpPanelY + 370, clrSilver, 8);
   _CreateLabel(_UiName("SCAN17"), "", InpPanelX + 8, InpPanelY + 386, clrSilver, 8);
   _CreateLabel(_UiName("SCAN18"), "", InpPanelX + 8, InpPanelY + 402, clrSilver, 8);
   _CreateLabel(_UiName("SCAN19"), "", InpPanelX + 8, InpPanelY + 418, clrSilver, 8);
   _CreateLabel(_UiName("STATUS"), "", InpPanelX + 8, InpPanelY + 436, clrYellow, 8);
   _CreateLabel(_UiName("LAST"), "", InpPanelX + 8, InpPanelY + 452, clrLime, 8);
}

void _DeleteDebugPanel()
{
   string names[28] = {
      _UiName("BG"),
      _UiName("TITLE"),
      _UiName("INFO"),
      _UiName("S0"),
      _UiName("S1"),
      _UiName("S2"),
      _UiName("SCANHDR"),
      _UiName("SCAN0"),
      _UiName("SCAN1"),
      _UiName("SCAN2"),
      _UiName("SCAN3"),
      _UiName("SCAN4"),
      _UiName("SCAN5"),
      _UiName("SCAN6"),
      _UiName("SCAN7"),
      _UiName("SCAN8"),
      _UiName("SCAN9"),
      _UiName("SCAN10"),
      _UiName("SCAN11"),
      _UiName("SCAN12"),
      _UiName("SCAN13"),
      _UiName("SCAN14"),
      _UiName("SCAN15"),
      _UiName("SCAN16"),
      _UiName("SCAN17"),
      _UiName("SCAN18"),
      _UiName("SCAN19"),
      _UiName("STATUS")
   };
   for(int i = 0; i < 28; i++)
      ObjectDelete(0, names[i]);
   ObjectDelete(0, _UiName("LAST"));
}

void _UpdateDebugPanel()
{
   if(!InpShowDebugPanel) return;

   string info = "chart=" + _Symbol + "/" + _GetTimeframeString()
               + "  indicator=" + InpIndicatorName
               + "  handle=" + IntegerToString(g_indicatorHandle)
               + "  buyBuf=" + IntegerToString(InpSignalBufferCall)
               + "  sellBuf=" + IntegerToString(InpSignalBufferPut)
               + "  confBuf=" + IntegerToString(InpConfidenceBuffer);

   ObjectSetString(0, _UiName("INFO"), OBJPROP_TEXT, info);
   ObjectSetString(0, _UiName("S0"), OBJPROP_TEXT, _FormatDbgShiftLine(0));
   ObjectSetString(0, _UiName("S1"), OBJPROP_TEXT, _FormatDbgShiftLine(1));
   ObjectSetString(0, _UiName("S2"), OBJPROP_TEXT, _FormatDbgShiftLine(2));
   ObjectSetString(0, _UiName("SCANHDR"), OBJPROP_TEXT,
                   "scan shift=" + IntegerToString(InpDebugScanShift)
                   + " buffers=" + IntegerToString(InpDebugScanBufferStart)
                   + ".." + IntegerToString(InpDebugScanBufferStart + InpDebugScanBufferCount - 1));
   ObjectSetString(0, _UiName("SCAN0"), OBJPROP_TEXT, g_dbgScanLines[0]);
   ObjectSetString(0, _UiName("SCAN1"), OBJPROP_TEXT, g_dbgScanLines[1]);
   ObjectSetString(0, _UiName("SCAN2"), OBJPROP_TEXT, g_dbgScanLines[2]);
   ObjectSetString(0, _UiName("SCAN3"), OBJPROP_TEXT, g_dbgScanLines[3]);
   ObjectSetString(0, _UiName("SCAN4"), OBJPROP_TEXT, g_dbgScanLines[4]);
   ObjectSetString(0, _UiName("SCAN5"), OBJPROP_TEXT, g_dbgScanLines[5]);
   ObjectSetString(0, _UiName("SCAN6"), OBJPROP_TEXT, g_dbgScanLines[6]);
   ObjectSetString(0, _UiName("SCAN7"), OBJPROP_TEXT, g_dbgScanLines[7]);
   ObjectSetString(0, _UiName("SCAN8"), OBJPROP_TEXT, g_dbgScanLines[8]);
   ObjectSetString(0, _UiName("SCAN9"), OBJPROP_TEXT, g_dbgScanLines[9]);
   ObjectSetString(0, _UiName("SCAN10"), OBJPROP_TEXT, g_dbgScanLines[10]);
   ObjectSetString(0, _UiName("SCAN11"), OBJPROP_TEXT, g_dbgScanLines[11]);
   ObjectSetString(0, _UiName("SCAN12"), OBJPROP_TEXT, g_dbgScanLines[12]);
   ObjectSetString(0, _UiName("SCAN13"), OBJPROP_TEXT, g_dbgScanLines[13]);
   ObjectSetString(0, _UiName("SCAN14"), OBJPROP_TEXT, g_dbgScanLines[14]);
   ObjectSetString(0, _UiName("SCAN15"), OBJPROP_TEXT, g_dbgScanLines[15]);
   ObjectSetString(0, _UiName("SCAN16"), OBJPROP_TEXT, g_dbgScanLines[16]);
   ObjectSetString(0, _UiName("SCAN17"), OBJPROP_TEXT, g_dbgScanLines[17]);
   ObjectSetString(0, _UiName("SCAN18"), OBJPROP_TEXT, g_dbgScanLines[18]);
   ObjectSetString(0, _UiName("SCAN19"), OBJPROP_TEXT, g_dbgScanLines[19]);
   ObjectSetString(0, _UiName("STATUS"), OBJPROP_TEXT, "status=" + g_dbgLastStatus);
   ObjectSetString(0, _UiName("LAST"), OBJPROP_TEXT, "last_signal=" + g_dbgLastSignal);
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

string _Trim(string s)
{
   StringTrimLeft(s);
   StringTrimRight(s);
   return(s);
}

string _NormalizeSymbol(string s)
{
   string t = _ToUpper(_Trim(s));
   StringReplace(t, "/", "");
   StringReplace(t, "-", "");
   StringReplace(t, "_", "");
   StringReplace(t, ".", "");
   StringReplace(t, " ", "");
   return(t);
}

string _GetTimeframeString()
{
   switch(_Period)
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
   }
   return("M1");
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

string _BuildSignalKey(string symbol, string direction, string timeframe, datetime signalTs, string eventId, int barShift, double confidencePercent)
{
   string sym = _ToLower(_NormalizeSymbol(symbol));
   string dir = _ToLower(_Trim(direction));
   string tf  = _ToLower(_Trim(timeframe));
   string eid = _Trim(eventId);
   string confPart = DoubleToString(confidencePercent, 2);
   string seed = sym + "|" + dir + "|" + tf + "|" + IntegerToString((int)signalTs) + "|" + eid + "|" + IntegerToString(barShift) + "|" + confPart;
   return("sig_" + sym + "_" + dir + "_" + tf + "_" + IntegerToString((int)signalTs) + "_" + _SignalHashSuffix(seed));
}

bool _PostSignalJson(string json, string requestLabel, string &responseText, int &statusCode)
{
   char data[];
   char result[];
   string resultHeaders = "";

   StringToCharArray(json, data, 0, WHOLE_ARRAY, CP_UTF8);

   string headers = "Content-Type: application/json\r\n";
   headers += "Accept: application/json\r\n";
   string bearer = _Trim(InpBearerToken);
   if(StringLen(bearer) > 0)
      headers += "Authorization: Bearer " + bearer + "\r\n";
   string rid = _Trim(InpRobotId);
   if(StringLen(rid) > 0)
      headers += "X-Robot-Id: " + rid + "\r\n";
   headers += "X-Client: mt5-iceberg-bridge\r\n";

   if(InpVerboseSignals)
      Print(requestLabel, " HTTP req: url=", InpApiUrl, " json=", json);

   ResetLastError();
   statusCode = WebRequest("POST", InpApiUrl, headers, 3000, data, result, resultHeaders);
   responseText = CharArrayToString(result);

   if(statusCode == -1)
   {
      int err = GetLastError();
      if(err == 4014 || err == 4060)
         Print("URL nao autorizada. Adicione o dominio em Ferramentas -> Opcoes -> Expert Advisors -> Permitir WebRequest.");
      else
         Print(requestLabel, " WebRequest falhou. Erro=", err);
      return(false);
   }

   if(statusCode >= 200 && statusCode < 300)
   {
      if(InpVerboseSignals)
         Print(requestLabel, " HTTP OK ", statusCode, " resp=", responseText);
      return(true);
   }

   Print(requestLabel, " HTTP FAIL ", statusCode, " resp=", responseText);
   return(false);
}

void _NotifySignal(string symbol, string direction, string timeframe, double confidencePercent)
{
   string dirUp = _ToUpper(direction);
   int digits = (int)SymbolInfoInteger(symbol, SYMBOL_DIGITS);
   if(digits <= 0) digits = _Digits;

   double price = 0.0;
   if(dirUp == "CALL")
   {
      if(!SymbolInfoDouble(symbol, SYMBOL_ASK, price))
         price = SymbolInfoDouble(symbol, SYMBOL_LAST);
   }
   else
   {
      if(!SymbolInfoDouble(symbol, SYMBOL_BID, price))
         price = SymbolInfoDouble(symbol, SYMBOL_LAST);
   }

   string msg = "ICEBERG " + dirUp + " " + symbol + " " + timeframe + " conf=" + DoubleToString(confidencePercent, 1) + "%";
   if(price > 0.0)
      msg += " preco=" + DoubleToString(price, digits);

   if(InpEnableSignalSound)
   {
      string snd = _Trim(InpSignalSoundFile);
      if(StringLen(snd) == 0) snd = "alert.wav";
      PlaySound(snd);
   }

   if(InpEnableSignalAlert)
      Alert(msg);
}

bool _ReadBufferValue(int bufferIndex, int shift, double &out)
{
   out = EMPTY_VALUE;
   if(bufferIndex < 0 || g_indicatorHandle == INVALID_HANDLE)
      return(false);

   double vals[];
   ArraySetAsSeries(vals, true);
   int copied = CopyBuffer(g_indicatorHandle, bufferIndex, shift, 1, vals);
   if(copied < 1)
      return(false);

   out = vals[0];
   return(MathIsValidNumber(out));
}

bool _IsSignalActiveValue(double value)
{
   if(!MathIsValidNumber(value) || value == EMPTY_VALUE)
      return(false);
   return(MathAbs(value) >= InpMinSignalBufferAbsValue);
}

bool _ResolveConfidencePercent(int shift, double &confidencePercent)
{
   confidencePercent = 0.0;
   if(InpConfidenceBuffer < 0)
      return(true);

   double raw = EMPTY_VALUE;
   if(!_ReadBufferValue(InpConfidenceBuffer, shift, raw))
      return(false);

   if(raw == EMPTY_VALUE || !MathIsValidNumber(raw))
      return(false);

   confidencePercent = raw;
   if(InpAutoScaleConfidenceFraction && confidencePercent >= 0.0 && confidencePercent <= 1.0001)
      confidencePercent *= 100.0;
   return(true);
}

bool _CanSendDirection(string direction, datetime barTime)
{
   datetime now = TimeCurrent();
   if(direction == "call")
   {
      if(g_lastCallBarSent == barTime)
         return(false);
      if(InpCooldownSeconds > 0 && g_lastCallSentAt > 0 && (now - g_lastCallSentAt) < InpCooldownSeconds)
         return(false);
      return(true);
   }

   if(g_lastPutBarSent == barTime)
      return(false);
   if(InpCooldownSeconds > 0 && g_lastPutSentAt > 0 && (now - g_lastPutSentAt) < InpCooldownSeconds)
      return(false);
   return(true);
}

void _MarkSent(string direction, datetime barTime)
{
   datetime now = TimeCurrent();
   if(direction == "call")
   {
      g_lastCallBarSent = barTime;
      g_lastCallSentAt = now;
   }
   else
   {
      g_lastPutBarSent = barTime;
      g_lastPutSentAt = now;
   }
}

bool _PollObjectSignals()
{
   if(!InpUseObjectSignalDetection)
      return(false);

   string direction = "";
   double confidencePercent = 0.0;
   string objectSummary = "";
   if(!_TryResolveIcebergFromObjects(direction, confidencePercent, objectSummary))
      return(false);

   g_dbgLastObject = objectSummary;

   datetime barTime = iTime(_Symbol, _Period, 0);
   if(barTime <= 0)
      barTime = TimeCurrent();

   if(confidencePercent > 0.0 && confidencePercent < InpMinConfidencePercent)
   {
      g_dbgLastStatus = "objeto iceberg conf=" + DoubleToString(confidencePercent, 2) + " abaixo do minimo";
      _UpdateDebugPanel();
      return(true);
   }

   if(!_CanSendDirection(direction, barTime))
   {
      g_dbgLastStatus = "objeto iceberg " + direction + " bloqueado/cooldown";
      _UpdateDebugPanel();
      return(true);
   }

   if(_SendIcebergSignal(direction, 0, barTime, confidencePercent, confidencePercent))
   {
      _MarkSent(direction, barTime);
      g_dbgLastStatus = "objeto iceberg " + direction + " enviado";
      _UpdateDebugPanel();
      return(true);
   }

   g_dbgLastStatus = "objeto iceberg detectado mas falhou envio";
   _UpdateDebugPanel();
   return(true);
}

bool _SendIcebergSignal(string direction, int shift, datetime barTime, double confidencePercent, double signalValue)
{
   string symbol = _Symbol;
   string timeframe = _GetTimeframeString();
   datetime signalTs = barTime;
   if(signalTs <= 0)
      signalTs = TimeCurrent();

   string eventId = InpIndicatorName + "_iceberg";
   string signalKey = _BuildSignalKey(symbol, direction, timeframe, signalTs, eventId, shift, confidencePercent);

   string json = "{";
   string rid = _Trim(InpRobotId);
   if(StringLen(rid) > 0)
      json += "\"robot_id\":\"" + rid + "\",";
   json += "\"symbol\":\"" + _NormalizeSymbol(symbol) + "\"";
   json += ",\"direction\":\"" + direction + "\"";
   json += ",\"timeframe\":\"" + timeframe + "\"";
   json += ",\"timestamp\":" + IntegerToString((int)signalTs);
   json += ",\"action\":\"execute\"";
   json += ",\"fonte\":\"" + _Trim(InpSignalFonte) + "\"";
   json += ",\"source\":\"metatrader_mt5\"";
   json += ",\"event\":\"signal\"";
   json += ",\"signal_key\":\"" + signalKey + "\"";
   json += ",\"indicator_name\":\"" + InpIndicatorName + "\"";
   json += ",\"indicator_event\":\"iceberg\"";
   json += ",\"confidence_percent\":" + DoubleToString(confidencePercent, 2);
   json += ",\"buffer_shift\":" + IntegerToString(shift);
   json += ",\"buffer_value\":" + DoubleToString(signalValue, 6);
   json += "}";

   string response = "";
   int status = 0;
   bool ok = _PostSignalJson(json, "ICEBERG", response, status);
   if(ok)
   {
      Print("ICEBERG enviado symbol=", symbol, " direction=", direction, " tf=", timeframe,
            " conf=", DoubleToString(confidencePercent, 2), " shift=", IntegerToString(shift),
            " signal_key=", signalKey);
      g_dbgLastSignal = symbol + " " + direction + " " + timeframe + " conf=" + DoubleToString(confidencePercent, 2) + " shift=" + IntegerToString(shift);
      _NotifySignal(symbol, direction, timeframe, confidencePercent);
   }
   return(ok);
}

void _PrimeExistingSignals()
{
   int maxShift = InpBarsToScan;
   if(maxShift < 1) maxShift = 1;

   for(int shift = 0; shift < maxShift; shift++)
   {
      if(shift == 0 && !InpScanCurrentBar) continue;
      if(shift == 1 && !InpScanPreviousBar) continue;
      datetime barTime = iTime(_Symbol, _Period, shift);
      if(barTime <= 0) continue;

      double buyVal = EMPTY_VALUE;
      double sellVal = EMPTY_VALUE;
      double confVal = EMPTY_VALUE;
      bool hasBuy = _ReadBufferValue(InpSignalBufferCall, shift, buyVal) && _IsSignalActiveValue(buyVal);
      bool hasSell = _ReadBufferValue(InpSignalBufferPut, shift, sellVal) && _IsSignalActiveValue(sellVal);
      bool hasConf = _ReadBufferValue(InpConfidenceBuffer, shift, confVal);
      if(shift < 3)
      {
         g_dbgBarTimes[shift] = barTime;
         g_dbgBuyVals[shift] = buyVal;
         g_dbgSellVals[shift] = sellVal;
         g_dbgConfVals[shift] = confVal;
         g_dbgBuyOk[shift] = hasBuy;
         g_dbgSellOk[shift] = hasSell;
         g_dbgConfOk[shift] = hasConf;
      }
      if(hasBuy)
         g_lastCallBarSent = barTime;
      if(hasSell)
         g_lastPutBarSent = barTime;
   }
   _ScanDebugBuffers();
   g_dbgLastStatus = "prime inicial concluido";
   _UpdateDebugPanel();
}

void _PollIndicatorSignals()
{
   if(g_indicatorHandle == INVALID_HANDLE)
   {
      g_dbgLastStatus = "handle invalido";
      _UpdateDebugPanel();
      return;
   }

   _AppendBufferDumpLog();
   _AppendObjectDumpLog();
   if(_PollObjectSignals())
      return;

   int maxShift = InpBarsToScan;
   if(maxShift < 1) maxShift = 1;
   bool foundAnyActive = false;
   g_dbgLastStatus = "varrendo buffers";
   _ScanDebugBuffers();

   for(int shift = 0; shift < maxShift; shift++)
   {
      if(shift == 0 && !InpScanCurrentBar) continue;
      if(shift == 1 && !InpScanPreviousBar) continue;
      datetime barTime = iTime(_Symbol, _Period, shift);
      if(barTime <= 0) continue;

      double buyVal = EMPTY_VALUE;
      double sellVal = EMPTY_VALUE;
      double confRaw = EMPTY_VALUE;
      bool buyRead = _ReadBufferValue(InpSignalBufferCall, shift, buyVal);
      bool sellRead = _ReadBufferValue(InpSignalBufferPut, shift, sellVal);
      bool confRead = _ReadBufferValue(InpConfidenceBuffer, shift, confRaw);
      bool hasBuy = buyRead && _IsSignalActiveValue(buyVal);
      bool hasSell = sellRead && _IsSignalActiveValue(sellVal);
      if(shift < 3)
      {
         g_dbgBarTimes[shift] = barTime;
         g_dbgBuyVals[shift] = buyVal;
         g_dbgSellVals[shift] = sellVal;
         g_dbgConfVals[shift] = confRaw;
         g_dbgBuyOk[shift] = buyRead;
         g_dbgSellOk[shift] = sellRead;
         g_dbgConfOk[shift] = confRead;
      }

      if(InpVerboseSignals)
      {
         string confDbg = "n/a";
         double confDbgVal = 0.0;
         if(_ResolveConfidencePercent(shift, confDbgVal))
            confDbg = DoubleToString(confDbgVal, 2);
         Print("ICEBERG scan shift=", shift,
               " buy=", DoubleToString(buyVal, 6),
               " sell=", DoubleToString(sellVal, 6),
               " conf=", confDbg);
      }

      if(!hasBuy && !hasSell)
         continue;
      foundAnyActive = true;

      double confidencePercent = 0.0;
      if(!_ResolveConfidencePercent(shift, confidencePercent))
      {
         g_dbgLastStatus = "shift=" + IntegerToString(shift) + " sem confidence valido";
         if(InpVerboseSignals)
            Print("ICEBERG ignorado: nao foi possivel ler confidence no buffer=", InpConfidenceBuffer, " shift=", shift);
         continue;
      }

      if(InpConfidenceBuffer >= 0 && confidencePercent < InpMinConfidencePercent)
      {
         g_dbgLastStatus = "shift=" + IntegerToString(shift) + " conf=" + DoubleToString(confidencePercent, 2) + " abaixo do minimo";
         if(InpVerboseSignals)
            Print("ICEBERG abaixo do limiar: conf=", DoubleToString(confidencePercent, 2), " min=", DoubleToString(InpMinConfidencePercent, 2), " shift=", shift);
         continue;
      }

      if(hasBuy && (!hasSell || MathAbs(buyVal) >= MathAbs(sellVal)))
      {
         if(_CanSendDirection("call", barTime) && _SendIcebergSignal("call", shift, barTime, confidencePercent, buyVal))
         {
            _MarkSent("call", barTime);
            g_dbgLastStatus = "sinal CALL enviado shift=" + IntegerToString(shift);
            _UpdateDebugPanel();
            return;
         }
         g_dbgLastStatus = "call elegivel mas bloqueado/cooldown shift=" + IntegerToString(shift);
      }

      if(hasSell)
      {
         if(_CanSendDirection("put", barTime) && _SendIcebergSignal("put", shift, barTime, confidencePercent, sellVal))
         {
            _MarkSent("put", barTime);
            g_dbgLastStatus = "sinal PUT enviado shift=" + IntegerToString(shift);
            _UpdateDebugPanel();
            return;
         }
         g_dbgLastStatus = "put elegivel mas bloqueado/cooldown shift=" + IntegerToString(shift);
      }
   }

   if(!foundAnyActive)
      g_dbgLastStatus = "sem iceberg ativo nos buffers";
   _UpdateDebugPanel();
}

int OnInit()
{
   _ResetDebugState();
   _DeleteDebugPanel();
   g_indicatorHandle = iCustom(_Symbol, _Period, InpIndicatorName);
   if(g_indicatorHandle == INVALID_HANDLE)
   {
      g_dbgLastStatus = "falha ao carregar indicador err=" + IntegerToString(GetLastError());
      _UpdateDebugPanel();
      Print("Falha ao carregar indicador: ", InpIndicatorName, " erro=", GetLastError());
      return(INIT_FAILED);
   }

   int timerSec = InpPollSeconds;
   if(timerSec < 1) timerSec = 1;
   EventSetTimer(timerSec);
   _PrimeExistingSignals();
   _WriteBufferDumpHeartbeat();
   Print("ICEBERG MT5 Bridge iniciado. indicator=", InpIndicatorName,
         " buy_buffer=", InpSignalBufferCall,
         " sell_buffer=", InpSignalBufferPut,
         " conf_buffer=", InpConfidenceBuffer,
         " min_conf=", DoubleToString(InpMinConfidencePercent, 2));
   if(InpBufferLogToFile)
      Print("ICEBERG dump de buffers ativo em ",
            _GetBufferDumpFullPath(),
            " start=", InpBufferLogBufferStart,
            " count=", InpBufferLogBufferCount,
            " max_shift=", InpBufferLogMaxShift);
   if(InpObjectScanEnabled && InpObjectLogToFile)
      Print("ICEBERG dump de objetos ativo em ",
            _GetObjectDumpFullPath(),
            " max_objects=", InpObjectScanMaxObjects,
            " filter=", InpObjectFilter);
   g_dbgLastStatus = "iniciado com sucesso";
   _UpdateDebugPanel();
   return(INIT_SUCCEEDED);
}

void OnDeinit(const int reason)
{
   EventKillTimer();
   if(g_indicatorHandle != INVALID_HANDLE)
      IndicatorRelease(g_indicatorHandle);
   g_indicatorHandle = INVALID_HANDLE;
   _DeleteDebugPanel();
}

void OnTick()
{
   return;
}

void OnTimer()
{
   _PollIndicatorSignals();
}
