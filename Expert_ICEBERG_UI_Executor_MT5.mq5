#property copyright "Copyright 2026, GC Softwares"
#property link      "https://gcsoftwares.com"
#property version   "1.00"
#property strict

#include <Trade/Trade.mqh>

input string InpBridgeFileName = "iceberg_ui_bridge.csv";
input double InpLots = 0.01;
input int    InpPollSeconds = 1;
input long   InpMagic = 26061415;
input int    InpMaxSignalAgeSeconds = 180;
input double InpMinConfidencePercent = 0.0;
input bool   InpEnableWhatsappNotify = true;
input string InpWhatsappApiUrl = "https://gcsoftwares.com/api/zapi/send";
input string InpWhatsappHttpMethod = "POST";
input string InpWhatsappNumber = "5548988358807";
input int    InpWhatsappTimeoutMs = 5000;
input bool   InpWhatsappNotifyOnOpen = true;
input bool   InpWhatsappNotifyOnClose = true;
input bool   InpIgnoreNewSignalWhileOwnPositionOpen = true;
input bool   InpCloseOppositePosition = true;
input bool   InpAllowSameDirectionStacking = false;
input bool   InpShowStatusPanel = true;
input int    InpPanelCorner = 1;
input int    InpPanelX = 18;
input int    InpPanelY = 18;
input bool   InpVerboseLog = true;

CTrade   g_trade;
datetime g_startedAt = 0;
string   g_status = "inicializando";
string   g_lastSignal = "-";
string   g_processedKeys[];
ulong    g_lastBridgePollMs = 0;
ulong    g_bridgeReadOffset = 0;
bool     g_bridgeOffsetInitialized = false;

string _Trim(string s)
{
   string t = s;
   StringTrimLeft(t);
   StringTrimRight(t);
   return(t);
}

string _DirectionLabel(string direction)
{
   if(direction == "call")
      return("COMPRA");
   if(direction == "put")
      return("VENDA");
   return(_ToUpper(_Trim(direction)));
}

string _HttpMethod()
{
   string method = _ToUpper(_Trim(InpWhatsappHttpMethod));
   if(method != "GET" && method != "POST")
      method = "POST";
   return(method);
}

string _UrlEncode(string value)
{
   string out = "";
   string src = value;
   int len = StringLen(src);
   for(int i = 0; i < len; i++)
   {
      ushort ch = (ushort)StringGetCharacter(src, i);
      if((ch >= '0' && ch <= '9') ||
         (ch >= 'A' && ch <= 'Z') ||
         (ch >= 'a' && ch <= 'z') ||
         ch == '-' || ch == '_' || ch == '.' || ch == '~')
      {
         out += StringSubstr(src, i, 1);
      }
      else if(ch == ' ')
         out += "%20";
      else if(ch == '\r')
         out += "%0D";
      else if(ch == '\n')
         out += "%0A";
      else
         out += StringFormat("%%%02X", (int)(ch & 0xFF));
   }
   return(out);
}

bool _SendWhatsappMessage(string message)
{
   if(!InpEnableWhatsappNotify)
      return(false);

   string baseUrl = _Trim(InpWhatsappApiUrl);
   string number = _Trim(InpWhatsappNumber);
   if(StringLen(baseUrl) == 0 || StringLen(number) == 0)
   {
      if(InpVerboseLog)
         Print("ICEBERG UI Executor: WhatsApp nao enviado, URL ou numero vazio.");
      return(false);
   }

   string payload = "number=" + _UrlEncode(number) + "&message=" + _UrlEncode(message);
   string method = _HttpMethod();
   string url = baseUrl;
   string headers = "Content-Type: application/x-www-form-urlencoded\r\n";
   char data[];
   ArrayResize(data, 0);
   if(method == "GET")
   {
      url += (StringFind(url, "?") >= 0 ? "&" : "?") + payload;
   }
   else
   {
      StringToCharArray(payload, data, 0, StringLen(payload));
   }

   char result[];
   ArrayResize(result, 0);
   string responseHeaders = "";
   ResetLastError();
   int httpCode = WebRequest(method, url, headers, InpWhatsappTimeoutMs, data, result, responseHeaders);
   if(httpCode < 200 || httpCode >= 300)
   {
      int err = GetLastError();
      g_status = "falha WhatsApp http=" + IntegerToString(httpCode);
      if(InpVerboseLog)
         Print("ICEBERG UI Executor: falha WhatsApp. method=", method,
               " url=", url,
               " http=", httpCode,
               " err=", err);
      return(false);
   }

   if(InpVerboseLog)
      Print("ICEBERG UI Executor: WhatsApp enviado com sucesso. http=", httpCode, " numero=", number);
   return(true);
}

void _NotifyOrderOpened(string signalKey,
                        string tradeSymbol,
                        string direction,
                        double confidencePercent,
                        double price,
                        double sl,
                        double tp,
                        int tpPoints,
                        int slPoints)
{
   if(!InpWhatsappNotifyOnOpen)
      return;
   int digits = (int)SymbolInfoInteger(tradeSymbol, SYMBOL_DIGITS);
   string message =
      "ICEBERG MT5 - ORDEM ABERTA\n" +
      "Ativo: " + tradeSymbol + "\n" +
      "Direcao: " + _DirectionLabel(direction) + "\n" +
      "Lote: " + DoubleToString(InpLots, 2) + "\n" +
      "Confianca: " + DoubleToString(confidencePercent, 2) + "%\n" +
      "Preco: " + DoubleToString(price, digits) + "\n" +
      "TP pts: " + IntegerToString(tpPoints) + " | SL pts: " + IntegerToString(slPoints) + "\n" +
      "TP preco: " + DoubleToString(tp, digits) + "\n" +
      "SL preco: " + DoubleToString(sl, digits) + "\n" +
      "Sinal: " + signalKey;
   _SendWhatsappMessage(message);
}

string _DealReasonLabel(long reason)
{
   if(reason == DEAL_REASON_TP)
      return("TAKE");
   if(reason == DEAL_REASON_SL)
      return("LOSS");
   if(reason == DEAL_REASON_SO)
      return("STOP OUT");
   if(reason == DEAL_REASON_EXPERT)
      return("FECHAMENTO");
   return("FECHAMENTO");
}

void _NotifyDealClosed(ulong dealTicket)
{
   if(!InpEnableWhatsappNotify || !InpWhatsappNotifyOnClose || dealTicket == 0)
      return;
   if(!HistoryDealSelect(dealTicket))
      return;

   if((long)HistoryDealGetInteger(dealTicket, DEAL_MAGIC) != InpMagic)
      return;

   long entry = HistoryDealGetInteger(dealTicket, DEAL_ENTRY);
   if(entry != DEAL_ENTRY_OUT && entry != DEAL_ENTRY_OUT_BY)
      return;

   string symbol = HistoryDealGetString(dealTicket, DEAL_SYMBOL);
   double profit = HistoryDealGetDouble(dealTicket, DEAL_PROFIT);
   double swap = HistoryDealGetDouble(dealTicket, DEAL_SWAP);
   double commission = HistoryDealGetDouble(dealTicket, DEAL_COMMISSION);
   double netResult = profit + swap + commission;
   double price = HistoryDealGetDouble(dealTicket, DEAL_PRICE);
   double volume = HistoryDealGetDouble(dealTicket, DEAL_VOLUME);
   long reason = HistoryDealGetInteger(dealTicket, DEAL_REASON);
   int digits = (int)SymbolInfoInteger(symbol, SYMBOL_DIGITS);

   string resultLabel = _DealReasonLabel(reason);
   if(reason != DEAL_REASON_TP && reason != DEAL_REASON_SL)
      resultLabel = (netResult >= 0.0 ? "TAKE" : "LOSS");

   string message =
      "ICEBERG MT5 - ORDEM FECHADA\n" +
      "Ativo: " + symbol + "\n" +
      "Resultado: " + resultLabel + "\n" +
      "Valor: " + DoubleToString(netResult, 2) + "\n" +
      "Volume: " + DoubleToString(volume, 2) + "\n" +
      "Preco fechamento: " + DoubleToString(price, digits) + "\n" +
      "Deal: " + IntegerToString((int)dealTicket);
   _SendWhatsappMessage(message);
}

string _ToUpper(string s)
{
   string t = s;
   StringToUpper(t);
   return(t);
}

string _NormalizeSymbol(string s)
{
   string t = _ToUpper(_Trim(s));
   StringReplace(t, "/", "");
   StringReplace(t, "-", "");
   StringReplace(t, "_", "");
   StringReplace(t, ".", "");
   StringReplace(t, " ", "");
   StringReplace(t, "(", "");
   StringReplace(t, ")", "");
   return(t);
}

string _BridgeFullPath()
{
   return(TerminalInfoString(TERMINAL_COMMONDATA_PATH) + "\\Files\\" + InpBridgeFileName);
}

void _BootstrapBridgeOffset()
{
   ResetLastError();
   int fh = FileOpen(InpBridgeFileName, FILE_READ | FILE_CSV | FILE_ANSI | FILE_COMMON | FILE_SHARE_READ | FILE_SHARE_WRITE, ';');
   if(fh == INVALID_HANDLE)
   {
      g_bridgeReadOffset = 0;
      g_bridgeOffsetInitialized = true;
      if(InpVerboseLog)
         Print("ICEBERG UI Executor: bridge ainda nao existe no init. path=", _BridgeFullPath());
      return;
   }

   g_bridgeReadOffset = (ulong)FileSize(fh);
   g_bridgeOffsetInitialized = true;
   if(InpVerboseLog)
      Print("ICEBERG UI Executor: offset inicial do bridge=", (long)g_bridgeReadOffset, " path=", _BridgeFullPath());
   FileClose(fh);
}

bool _SignalWantsOtc(string signalSymbol)
{
   return(StringFind(_NormalizeSymbol(signalSymbol), "OTC") >= 0);
}

bool _HasProcessedKey(string signalKey)
{
   string key = _Trim(signalKey);
   if(StringLen(key) == 0)
      return(true);
   int total = ArraySize(g_processedKeys);
   for(int i = 0; i < total; i++)
   {
      if(g_processedKeys[i] == key)
         return(true);
   }
   return(false);
}

void _RememberProcessedKey(string signalKey)
{
   string key = _Trim(signalKey);
   if(StringLen(key) == 0 || _HasProcessedKey(key))
      return;
   int total = ArraySize(g_processedKeys);
   ArrayResize(g_processedKeys, total + 1);
   g_processedKeys[total] = key;
   if(ArraySize(g_processedKeys) > 500)
   {
      for(int i = 1; i < ArraySize(g_processedKeys); i++)
         g_processedKeys[i - 1] = g_processedKeys[i];
      ArrayResize(g_processedKeys, 500);
   }
}

string _ResolveTradeSymbol(string signalSymbol)
{
   string raw = _Trim(signalSymbol);
   if(StringLen(raw) == 0)
      return("");

   string wantedNorm = _NormalizeSymbol(raw);
   string wantedBase = wantedNorm;
   StringReplace(wantedBase, "OTC", "");
   bool wantsOtc = _SignalWantsOtc(raw);

   string best = "";
   int bestScore = -1;
   int total = SymbolsTotal(false);
   for(int i = 0; i < total; i++)
   {
      string candidate = SymbolName(i, false);
      if(StringLen(candidate) == 0)
         continue;
      string candidateNorm = _NormalizeSymbol(candidate);
      bool candidateOtc = (StringFind(candidateNorm, "OTC") >= 0);
      int score = -1;
      if(candidateNorm == wantedNorm)
         score = 1000;
      else if(StringLen(wantedBase) > 0 && candidateNorm == wantedBase)
         score = wantsOtc ? 100 : 950;
      else if(StringLen(wantedBase) > 0 && StringFind(candidateNorm, wantedBase) == 0)
         score = (wantsOtc == candidateOtc ? 900 : 500);
      else if(StringLen(wantedBase) > 0 && StringFind(candidateNorm, wantedBase) >= 0)
         score = (wantsOtc == candidateOtc ? 700 : 300);

      if(score > bestScore)
      {
         bestScore = score;
         best = candidate;
      }
   }

   if(bestScore < 0)
      return("");
   if(!SymbolSelect(best, true))
      return("");
   return(best);
}

bool _HasForeignPosition(string symbol)
{
   for(int i = PositionsTotal() - 1; i >= 0; i--)
   {
      ulong ticket = PositionGetTicket(i);
      if(ticket == 0 || !PositionSelectByTicket(ticket))
         continue;
      if(PositionGetString(POSITION_SYMBOL) != symbol)
         continue;
      if((long)PositionGetInteger(POSITION_MAGIC) != InpMagic)
         return(true);
   }
   return(false);
}

bool _HasOwnPositionDirection(string symbol, string direction)
{
   for(int i = PositionsTotal() - 1; i >= 0; i--)
   {
      ulong ticket = PositionGetTicket(i);
      if(ticket == 0 || !PositionSelectByTicket(ticket))
         continue;
      if(PositionGetString(POSITION_SYMBOL) != symbol)
         continue;
      if((long)PositionGetInteger(POSITION_MAGIC) != InpMagic)
         continue;
      ENUM_POSITION_TYPE posType = (ENUM_POSITION_TYPE)PositionGetInteger(POSITION_TYPE);
      if(direction == "call" && posType == POSITION_TYPE_BUY)
         return(true);
      if(direction == "put" && posType == POSITION_TYPE_SELL)
         return(true);
   }
   return(false);
}

bool _HasOwnPosition(string symbol)
{
   for(int i = PositionsTotal() - 1; i >= 0; i--)
   {
      ulong ticket = PositionGetTicket(i);
      if(ticket == 0 || !PositionSelectByTicket(ticket))
         continue;
      if(PositionGetString(POSITION_SYMBOL) != symbol)
         continue;
      if((long)PositionGetInteger(POSITION_MAGIC) != InpMagic)
         continue;
      return(true);
   }
   return(false);
}

bool _CloseOwnPositions(string symbol)
{
   for(int i = PositionsTotal() - 1; i >= 0; i--)
   {
      ulong ticket = PositionGetTicket(i);
      if(ticket == 0 || !PositionSelectByTicket(ticket))
         continue;
      if(PositionGetString(POSITION_SYMBOL) != symbol)
         continue;
      if((long)PositionGetInteger(POSITION_MAGIC) != InpMagic)
         continue;
      if(!g_trade.PositionClose(ticket))
      {
         g_status = "falha fechando posicao " + symbol;
         return(false);
      }
   }
   return(true);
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
   ObjectSetInteger(0, name, OBJPROP_SELECTABLE, false);
}

void _CreateRect(string name, int x, int y, int w, int h, color bg)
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
   ObjectSetInteger(0, name, OBJPROP_SELECTABLE, false);
}

void _UpdatePanel()
{
   if(!InpShowStatusPanel)
      return;
   _CreateRect("ICEBERG_UI_EXEC_BG", InpPanelX, InpPanelY, 560, 68, C'22,22,22');
   _CreateLabel("ICEBERG_UI_EXEC_STATUS", "ICEBERG UI Executor | " + g_status, InpPanelX + 8, InpPanelY + 8, clrWhite, 9);
   _CreateLabel("ICEBERG_UI_EXEC_LAST", "Ultimo: " + g_lastSignal, InpPanelX + 8, InpPanelY + 28, clrAqua, 8);
   _CreateLabel("ICEBERG_UI_EXEC_FILE", "Arquivo: " + _BridgeFullPath(), InpPanelX + 8, InpPanelY + 46, clrSilver, 7);
}

void _DeletePanel()
{
   ObjectDelete(0, "ICEBERG_UI_EXEC_BG");
   ObjectDelete(0, "ICEBERG_UI_EXEC_STATUS");
   ObjectDelete(0, "ICEBERG_UI_EXEC_LAST");
   ObjectDelete(0, "ICEBERG_UI_EXEC_FILE");
}

bool _ExecuteSignal(string signalKey,
                    string signalSymbol,
                    string direction,
                    double confidencePercent,
                    int tpPoints,
                    int slPoints)
{
   string tradeSymbol = _ResolveTradeSymbol(signalSymbol);
   if(StringLen(tradeSymbol) == 0)
   {
      g_status = "simbolo nao encontrado: " + signalSymbol;
      if(InpVerboseLog)
         Print("ICEBERG UI Executor: ignorado, simbolo nao encontrado. signal_key=", signalKey, " signalSymbol=", signalSymbol);
      return(false);
   }

   if(_HasForeignPosition(tradeSymbol))
   {
      g_status = "posicao externa aberta em " + tradeSymbol;
      if(InpVerboseLog)
         Print("ICEBERG UI Executor: ignorado, posicao externa aberta em ", tradeSymbol, " signal_key=", signalKey);
      return(false);
   }

   if(InpIgnoreNewSignalWhileOwnPositionOpen && _HasOwnPosition(tradeSymbol))
   {
      g_status = "posicao propria em andamento " + tradeSymbol;
      g_lastSignal = signalKey;
      if(InpVerboseLog)
         Print("ICEBERG UI Executor: ignorado, ja existe posicao aberta no ativo ", tradeSymbol, " signal_key=", signalKey);
      return(true);
   }

   bool sameDirectionOpen = _HasOwnPositionDirection(tradeSymbol, direction);
   if(sameDirectionOpen && !InpAllowSameDirectionStacking)
   {
      g_status = "sinal repetido no mesmo sentido " + tradeSymbol;
      g_lastSignal = signalKey;
      if(InpVerboseLog)
         Print("ICEBERG UI Executor: ignorado, mesma direcao ja aberta em ", tradeSymbol, " signal_key=", signalKey);
      return(true);
   }

   bool oppositeDirectionOpen = _HasOwnPositionDirection(tradeSymbol, (direction == "call" ? "put" : "call"));
   if(oppositeDirectionOpen)
   {
      if(!InpCloseOppositePosition)
      {
         g_status = "oposta aberta e reversao OFF " + tradeSymbol;
         if(InpVerboseLog)
            Print("ICEBERG UI Executor: ignorado, posicao oposta aberta e reversao OFF em ", tradeSymbol, " signal_key=", signalKey);
         return(false);
      }
      if(!_CloseOwnPositions(tradeSymbol))
         return(false);
   }

   MqlTick tick;
   if(!SymbolInfoTick(tradeSymbol, tick))
   {
      g_status = "falha lendo tick " + tradeSymbol;
      if(InpVerboseLog)
         Print("ICEBERG UI Executor: falha lendo tick. symbol=", tradeSymbol, " signal_key=", signalKey, " err=", GetLastError());
      return(false);
   }

   double point = SymbolInfoDouble(tradeSymbol, SYMBOL_POINT);
   int stopsLevel = (int)SymbolInfoInteger(tradeSymbol, SYMBOL_TRADE_STOPS_LEVEL);
   int tpAdj = MathMax(tpPoints, (tpPoints > 0 ? stopsLevel : 0));
   int slAdj = MathMax(slPoints, (slPoints > 0 ? stopsLevel : 0));
   double price = (direction == "call" ? tick.ask : tick.bid);
   double sl = 0.0;
   double tp = 0.0;
   if(slAdj > 0)
      sl = (direction == "call" ? price - slAdj * point : price + slAdj * point);
   if(tpAdj > 0)
      tp = (direction == "call" ? price + tpAdj * point : price - tpAdj * point);

   g_trade.SetExpertMagicNumber(InpMagic);
   g_trade.SetDeviationInPoints(20);
   g_trade.SetTypeFillingBySymbol(tradeSymbol);

   string comment = "ICEBERG_UI|" + signalKey;
   bool sent = false;
   if(InpVerboseLog)
      Print("ICEBERG UI Executor: tentando ordem. signal_key=", signalKey,
            " tradeSymbol=", tradeSymbol,
            " dir=", direction,
            " lots=", DoubleToString(InpLots, 2),
            " price=", DoubleToString(price, (int)SymbolInfoInteger(tradeSymbol, SYMBOL_DIGITS)),
            " sl=", DoubleToString(sl, (int)SymbolInfoInteger(tradeSymbol, SYMBOL_DIGITS)),
            " tp=", DoubleToString(tp, (int)SymbolInfoInteger(tradeSymbol, SYMBOL_DIGITS)),
            " tpPts=", tpPoints,
            " slPts=", slPoints);
   if(direction == "call")
      sent = g_trade.Buy(InpLots, tradeSymbol, 0.0, sl, tp, comment);
   else if(direction == "put")
      sent = g_trade.Sell(InpLots, tradeSymbol, 0.0, sl, tp, comment);

   if(!sent)
   {
      g_status = "falha ordem " + tradeSymbol + " rc=" + IntegerToString((int)g_trade.ResultRetcode());
      if(InpVerboseLog)
         Print("ICEBERG UI Executor: falha ordem. signal_key=", signalKey,
               " symbol=", tradeSymbol,
               " retcode=", (int)g_trade.ResultRetcode(),
               " desc=", g_trade.ResultRetcodeDescription(),
               " lastError=", GetLastError());
      return(false);
   }

   g_lastSignal = signalKey + " " + tradeSymbol + " " + direction + " conf=" + DoubleToString(confidencePercent, 2);
   g_status = "ordem enviada " + tradeSymbol;
   if(InpVerboseLog)
      Print("ICEBERG UI Executor: ordem enviada com sucesso. signal_key=", signalKey, " symbol=", tradeSymbol, " order=", g_trade.ResultOrder(), " deal=", g_trade.ResultDeal());
   _NotifyOrderOpened(signalKey, tradeSymbol, direction, confidencePercent, price, sl, tp, tpPoints, slPoints);
   return(true);
}

void _ProcessBridgeFile()
{
   ResetLastError();
   int fh = FileOpen(InpBridgeFileName, FILE_READ | FILE_CSV | FILE_ANSI | FILE_COMMON | FILE_SHARE_READ | FILE_SHARE_WRITE, ';');
   if(fh == INVALID_HANDLE)
   {
      int err = GetLastError();
      if(err == 5004 || err == 5019)
         g_status = "aguardando arquivo " + InpBridgeFileName;
      else
         g_status = "falha abrir arquivo err=" + IntegerToString(err);
      if(InpVerboseLog)
         Print("ICEBERG UI Executor: FileOpen falhou. err=", err, " path=", _BridgeFullPath());
      _UpdatePanel();
      return;
   }

   if(!g_bridgeOffsetInitialized)
      g_bridgeOffsetInitialized = true;

   ulong fileSize = (ulong)FileSize(fh);
   if(g_bridgeReadOffset > fileSize)
      g_bridgeReadOffset = 0;
   if(g_bridgeReadOffset > 0)
      FileSeek(fh, (long)g_bridgeReadOffset, SEEK_SET);

   while(!FileIsEnding(fh))
   {
      string exportedAtTxt = FileReadString(fh);
      if(FileIsEnding(fh) && StringLen(exportedAtTxt) == 0)
         break;
      string signalKey = FileReadString(fh);
      string symbol = FileReadString(fh);
      string direction = _Trim(FileReadString(fh));
      string timeframe = FileReadString(fh);
      string signalTsTxt = FileReadString(fh);
      string confidenceTxt = FileReadString(fh);
      string tpTxt = FileReadString(fh);
      string slTxt = FileReadString(fh);
      string stage = FileReadString(fh);

      if(exportedAtTxt == "exported_at")
         continue;

      signalKey = _Trim(signalKey);
      symbol = _Trim(symbol);
      if(StringLen(signalKey) == 0 || StringLen(symbol) == 0)
         continue;
      if(_HasProcessedKey(signalKey))
         continue;

      if(InpVerboseLog)
         Print("ICEBERG UI Executor: sinal lido key=", signalKey, " symbol=", symbol, " dir=", direction, " tf=", timeframe, " stage=", stage);

      double confidencePercent = StringToDouble(confidenceTxt);
      int tpPoints = (int)StringToInteger(tpTxt);
      int slPoints = (int)StringToInteger(slTxt);
      if(confidencePercent < InpMinConfidencePercent)
      {
         if(InpVerboseLog)
            Print("ICEBERG UI Executor: ignorado por confianca baixa. signal_key=", signalKey, " conf=", DoubleToString(confidencePercent, 2), " min=", DoubleToString(InpMinConfidencePercent, 2));
         _RememberProcessedKey(signalKey);
         continue;
      }

      bool handled = _ExecuteSignal(signalKey, symbol, direction, confidencePercent, tpPoints, slPoints);
      if(handled || StringLen(stage) > 0 || StringLen(timeframe) > 0 || StringLen(signalTsTxt) > 0)
         _RememberProcessedKey(signalKey);
   }

   g_bridgeReadOffset = (ulong)FileTell(fh);
   FileClose(fh);
   _UpdatePanel();
}

void _ProcessBridgeFileIfDue()
{
   ulong nowMs = GetTickCount64();
   ulong minGapMs = (ulong)MathMax(250, InpPollSeconds * 1000);
   if(g_lastBridgePollMs > 0 && nowMs >= g_lastBridgePollMs && (nowMs - g_lastBridgePollMs) < minGapMs)
      return;
   g_lastBridgePollMs = nowMs;
   _ProcessBridgeFile();
}

int OnInit()
{
   g_startedAt = TimeCurrent();
   g_trade.SetExpertMagicNumber(InpMagic);
    _BootstrapBridgeOffset();
   EventSetTimer(MathMax(1, InpPollSeconds));
   g_status = "monitorando " + InpBridgeFileName;
   if(InpVerboseLog)
      Print("ICEBERG UI Executor iniciado. Arquivo monitorado: ", _BridgeFullPath());
   _UpdatePanel();
   return(INIT_SUCCEEDED);
}

void OnDeinit(const int reason)
{
   EventKillTimer();
   _DeletePanel();
}

void OnTimer()
{
   _ProcessBridgeFileIfDue();
}

void OnTick()
{
   _ProcessBridgeFileIfDue();
}

void OnTradeTransaction(const MqlTradeTransaction &trans,
                        const MqlTradeRequest &request,
                        const MqlTradeResult &result)
{
   if(trans.type != TRADE_TRANSACTION_DEAL_ADD || trans.deal == 0)
      return;
   _NotifyDealClosed(trans.deal);
}
