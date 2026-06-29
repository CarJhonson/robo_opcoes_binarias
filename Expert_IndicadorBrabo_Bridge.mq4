//+------------------------------------------------------------------+
//|                                Expert_IndicadorBrabo_Bridge.mq4  |
//|                                  Copyright 2024, GC Softwares    |
//|                                       https://gcsoftwares.com    |
//+------------------------------------------------------------------+
#property copyright "Copyright 2024, GC Softwares"
#property link      "https://gcsoftwares.com"
#property version   "1.20"
#property strict

//--- Parametros de Entrada
input string   InpApiUrl = "https://gcsoftwares.com/api/signals";
input string   InpBearerToken = "wcClv0vHJmGSXTuDBJOAJXMj7EKg0lDP9kVwKzu9KUAGp4o3IyjBGhXjWgGG66oC";
input bool     InpSendToCloud = true;                   // Enviar via POST para a Nuvem?
input bool     InpSaveToFile = false;                   // Salvar em arquivo local (para o robô local)?
input string   InpSignalFonte = "brabo";               // Fonte enviada ao painel/robô

input string   InpIndicatorName = "IndicadorBraboPro";  // Nome exato do indicador
input int      InpSignalBufferCall = 0;                 // Buffer de COMPRA
input int      InpSignalBufferPut = 1;                  // Buffer de VENDA
input int      InpPingInterval = 10;                    // Ping a cada 10s (apenas arquivo)
input bool     InpEnablePing = false;                   // Ativar/Desativar Pings locais
input bool     InpUseTrendFilter = true;                // Filtrar sinais apenas a favor da tendencia
input int      InpTrendFastMAPeriod = 9;                // Periodo da media rapida
input int      InpTrendSlowMAPeriod = 21;               // Periodo da media lenta
input int      InpTrendSlopeLookback = 10;              // Quantos candles olhar para validar inclinacao
input ENUM_MA_METHOD InpTrendMAMethod = MODE_EMA;       // Metodo da media
input ENUM_APPLIED_PRICE InpTrendAppliedPrice = PRICE_CLOSE; // Preco aplicado nas medias
input double   InpTrendMinSeparationPoints = 12.0;      // Distancia minima entre as medias em pontos
input bool     InpUseAdxFilter = true;                  // Exigir ADX minimo para considerar tendencia
input int      InpAdxPeriod = 14;                       // Periodo do ADX
input double   InpAdxMinValue = 15.0;                   // Valor minimo do ADX

//--- Variaveis Globais
datetime lastSignalTime = 0;
datetime lastPingTime = 0;
bool     g_pendingActive = false;
bool     g_pendingIsCall = false;
datetime g_pendingEntryBarTime = 0;
datetime g_pendingSignalTs = 0;
string   g_pendingSignalKey = "";
string   g_pendingSignalTf = "";
string   g_pendingFonte = "";

int OnInit()
{
   Print("EA Bridge MT4 Cloud: Iniciado.");
   if(InpSendToCloud) Print(">> Modo NUVEM Ativado: Enviando para ", InpApiUrl);
   if(InpSaveToFile)  Print(">> Modo LOCAL Ativado: Salvando arquivos .signal");
   
   return(INIT_SUCCEEDED);
}

void OnDeinit(const int reason) {}

void OnTick()
{
   _ProcessPendingVirtualResult();

   // 1. Lógica de Ping (Somente Local)
   if(InpEnablePing && InpSaveToFile && TimeCurrent() - lastPingTime >= InpPingInterval)
   {
      SendLocalSignal("ping", "ping", true); 
      lastPingTime = TimeCurrent();
   }

   // 2. Lógica de Sinais do Indicador (Varre o candle atual e o anterior)
   for(int i=0; i<=1; i++) {
      double buySignal = iCustom(_Symbol, _Period, InpIndicatorName, InpSignalBufferCall, i);
      double sellSignal = iCustom(_Symbol, _Period, InpIndicatorName, InpSignalBufferPut, i);
      
      bool isBuy = (buySignal != 0 && buySignal != EMPTY_VALUE);
      bool isSell = (sellSignal != 0 && sellSignal != EMPTY_VALUE);
      
      if((isBuy || isSell) && lastSignalTime != Time[i])
      {
         string dir = isBuy ? "call" : "put";
         string tf = _GetTimeframeString();
         string fonte = _ResolveSignalFonte();

         if(InpUseTrendFilter && !_TrendAllowsDirection(dir, i))
         {
            Print("EA Bridge: sinal bloqueado pelo filtro de tendencia no candle ", i, " - ", dir);
            continue;
         }
         
         // Envio Local (Arquivo)
         if(InpSaveToFile) {
            SendLocalSignal(dir, "execute", false);
         }
         
         // Envio Nuvem (POST)
         bool cloudOk = true;
         datetime signalTs = 0;
         string signalKey = "";
         if(InpSendToCloud) {
            cloudOk = SendCloudExecuteSignal(_Symbol, dir, tf, fonte, signalTs, signalKey);
         }

         if(cloudOk && InpSendToCloud)
         {
            datetime pendingEntryBarTime = Time[0];
            int tfSeconds = _CurrentTfSeconds();
            if(i == 0)
               pendingEntryBarTime += tfSeconds;
            _StartPendingVirtualResult((dir == "call"), pendingEntryBarTime, signalTs, signalKey, tf, fonte);
         }
         
         lastSignalTime = Time[i];
         Print("EA Bridge: SINAL DETECTADO no candle ", i, " - ", dir);
         break; 
      }
   }
}

//+------------------------------------------------------------------+
//| Valida se a tendencia das medias favorece a direcao do sinal     |
//+------------------------------------------------------------------+
bool _TrendAllowsDirection(string direction, int shift)
{
   int fastPeriod = MathMax(1, InpTrendFastMAPeriod);
   int slowPeriod = MathMax(fastPeriod + 1, InpTrendSlowMAPeriod);
   int slopeLookback = MathMax(1, InpTrendSlopeLookback);

   double fastNow = iMA(_Symbol, _Period, fastPeriod, 0, InpTrendMAMethod, InpTrendAppliedPrice, shift);
   double slowNow = iMA(_Symbol, _Period, slowPeriod, 0, InpTrendMAMethod, InpTrendAppliedPrice, shift);
   double fastPrev = iMA(_Symbol, _Period, fastPeriod, 0, InpTrendMAMethod, InpTrendAppliedPrice, shift + slopeLookback);
   double slowPrev = iMA(_Symbol, _Period, slowPeriod, 0, InpTrendMAMethod, InpTrendAppliedPrice, shift + slopeLookback);
   double separationPoints = MathAbs(fastNow - slowNow) / Point;
   double adxValue = iADX(_Symbol, _Period, MathMax(1, InpAdxPeriod), PRICE_CLOSE, MODE_MAIN, shift);

   if(separationPoints < MathMax(0.0, InpTrendMinSeparationPoints))
      return false;

   if(InpUseAdxFilter && adxValue < InpAdxMinValue)
      return false;

   bool trendUp = (fastNow > slowNow && fastNow > fastPrev && slowNow >= slowPrev);
   bool trendDown = (fastNow < slowNow && fastNow < fastPrev && slowNow <= slowPrev);

   if(direction == "call")
      return trendUp;
   if(direction == "put")
      return trendDown;
   return true;
}

//+------------------------------------------------------------------+
//| Retorna o timeframe formatado como string (M1, M5, etc)          |
//+------------------------------------------------------------------+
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

//+------------------------------------------------------------------+
//| Envia o sinal via POST HTTP para a Nuvem (Laravel)               |
//+------------------------------------------------------------------+
void SendCloudSignal(string symbol, string direction, string timeframe)
{
   datetime ignoredTs = 0;
   string ignoredKey = "";
   SendCloudExecuteSignal(symbol, direction, timeframe, _ResolveSignalFonte(), ignoredTs, ignoredKey);
}

bool SendCloudExecuteSignal(string symbol, string direction, string timeframe, string fonte, datetime &signalTs, string &signalKey)
{
   char data[];
   char result[];
   string result_headers;
   string dir = _NormalizeDirection(direction);
   string tf = StringTrimLeft(StringTrimRight(timeframe));
   if(StringLen(tf) == 0) tf = _GetTimeframeString();
   string src = _ResolveSignalFonte();
   if(StringLen(StringTrimLeft(StringTrimRight(fonte))) > 0)
      src = StringTrimLeft(StringTrimRight(fonte));
   signalTs = TimeCurrent();
   signalKey = _BuildSignalKey(symbol, dir, tf, signalTs, Time[0]);
   
   string json = "{";
   json += "\"symbol\":\"" + symbol + "\"";
   json += ",\"direction\":\"" + dir + "\"";
   json += ",\"timeframe\":\"" + tf + "\"";
   json += ",\"timestamp\":" + IntegerToString((int)signalTs);
   json += ",\"event\":\"execute\"";
   json += ",\"signal_key\":\"" + signalKey + "\"";
   json += ",\"fonte\":\"" + src + "\"";
   json += ",\"source\":\"metatrader\"";
   json += "}";
   
   int len = StringLen(json);
   ArrayResize(data, len);
   for(int i=0; i<len; i++) data[i] = (char)StringGetCharacter(json, i);
   
   string headers = "Content-Type: application/json\r\n";
   headers += "Accept: application/json\r\n";
   headers += "Authorization: Bearer " + InpBearerToken + "\r\n";
   
   ResetLastError();
   int res = WebRequest("POST", InpApiUrl, headers, 1500, data, result, result_headers);
   
   if(res == -1)
   {
      int err = GetLastError();
      if(err == 4060) 
         Print("ERRO NUVEM: URL não autorizada. Adicione 'https://gcsoftwares.com' em Ferramentas -> Opções -> Experts -> Permitir WebRequest.");
      else
         Print("ERRO NUVEM: Falha ao enviar WebRequest. Código: ", err);
      signalTs = 0;
      signalKey = "";
      return(false);
   }
   else if(res >= 200 && res < 300)
   {
      Print("SUCESSO NUVEM: Sinal enviado para o Painel! (", symbol, " ", dir, ") key=", signalKey);
      return(true);
   }
   else
   {
      string response = CharArrayToString(result);
      Print("ERRO NUVEM: Servidor retornou ", res, ". Resposta: ", response);
      if(res == 422) Print("JSON Enviado: ", json);
      signalTs = 0;
      signalKey = "";
      return(false);
   }
}

//+------------------------------------------------------------------+
//| Envia o sinal via arquivo local (Para o robô na mesma máquina)   |
//+------------------------------------------------------------------+
void SendLocalSignal(string direction, string action, bool isPing=false)
{
   string fonte = StringTrimLeft(StringTrimRight(InpSignalFonte));
   if(StringLen(fonte) == 0) fonte = "brabo";
   string json = "{\"symbol\":\"" + _Symbol + "\", \"direction\":\"" + direction + "\", \"action\":\"" + action + "\", \"fonte\":\"" + fonte + "\"}";
   
   string filename;
   if(isPing) {
      filename = "ping_" + IntegerToString(WindowHandle(_Symbol, _Period)) + ".signal";
   } else {
      filename = "trade_" + IntegerToString(GetTickCount()) + ".signal";
   }
   
   int handle = FileOpen(filename, FILE_WRITE|FILE_BIN);
   if(handle != INVALID_HANDLE) {
      FileWriteString(handle, json);
      FileClose(handle);
   }
}

void _StartPendingVirtualResult(bool isCall, datetime entryBarTime, datetime signalTs, string signalKey, string timeframe, string fonte)
{
   if(signalTs <= 0 || StringLen(signalKey) == 0) return;
   g_pendingActive = true;
   g_pendingIsCall = isCall;
   g_pendingEntryBarTime = entryBarTime;
   g_pendingSignalTs = signalTs;
   g_pendingSignalKey = signalKey;
   g_pendingSignalTf = timeframe;
   g_pendingFonte = fonte;
   Print("Virtual pending iniciado: ", _Symbol, " ", (isCall ? "call" : "put"),
         " entry_bar=", TimeToString(entryBarTime, TIME_DATE|TIME_MINUTES),
         " signal_key=", signalKey);
}

void _ClearPendingVirtualResult()
{
   g_pendingActive = false;
   g_pendingIsCall = false;
   g_pendingEntryBarTime = 0;
   g_pendingSignalTs = 0;
   g_pendingSignalKey = "";
   g_pendingSignalTf = "";
   g_pendingFonte = "";
}

void _ProcessPendingVirtualResult()
{
   if(!g_pendingActive) return;

   int shift = iBarShift(_Symbol, _Period, g_pendingEntryBarTime, true);
   if(shift < 1) return;

   double entryPrice = iOpen(_Symbol, _Period, shift);
   double closePrice = iClose(_Symbol, _Period, shift);
   if(entryPrice <= 0.0 || closePrice <= 0.0) return;

   double diff = (g_pendingIsCall ? (closePrice - entryPrice) : (entryPrice - closePrice));
   string resultValue = "draw";
   if(diff > 0.0) resultValue = "win";
   else if(diff < 0.0) resultValue = "loss";

   bool ok = SendCloudSignalResult(
      _Symbol,
      (g_pendingIsCall ? "call" : "put"),
      g_pendingSignalTf,
      g_pendingSignalTs,
      g_pendingSignalKey,
      resultValue,
      diff / Point,
      closePrice,
      TimeCurrent(),
      g_pendingFonte
   );

   if(ok)
   {
      Print("Virtual pending fechado: ", _Symbol, " ", (g_pendingIsCall ? "call" : "put"),
            " result=", resultValue, " entry=", DoubleToString(entryPrice, Digits),
            " close=", DoubleToString(closePrice, Digits));
      _ClearPendingVirtualResult();
   }
}

bool SendCloudSignalResult(string symbol, string direction, string timeframe, datetime signalTs, string signalKey, string resultValue, double profitEstimate, double closePrice, datetime resolvedTs, string fonte)
{
   string dir = _NormalizeDirection(direction);
   string tf = StringTrimLeft(StringTrimRight(timeframe));
   if(StringLen(tf) == 0) tf = _GetTimeframeString();
   string resultNorm = _ToLower(StringTrimLeft(StringTrimRight(resultValue)));
   if(resultNorm != "win" && resultNorm != "loss" && resultNorm != "draw")
      resultNorm = "draw";
   if(signalTs <= 0 || StringLen(signalKey) == 0) return(false);

   string json = "{";
   json += "\"symbol\":\"" + symbol + "\"";
   json += ",\"direction\":\"" + dir + "\"";
   json += ",\"timeframe\":\"" + tf + "\"";
   json += ",\"timestamp\":" + IntegerToString((int)signalTs);
   json += ",\"event\":\"signal_result\"";
   json += ",\"signal_key\":\"" + signalKey + "\"";
   json += ",\"result\":\"" + resultNorm + "\"";
   json += ",\"profit_estimate\":" + DoubleToString(profitEstimate, 2);
   json += ",\"close_price\":" + DoubleToString(closePrice, Digits);
   json += ",\"resolved_ts\":" + IntegerToString((int)resolvedTs);
   json += ",\"fonte\":\"" + _ResolveSignalFonteFrom(fonte) + "\"";
   json += ",\"source\":\"metatrader\"";
   json += "}";

   char data[];
   char result[];
   string result_headers;
   int len = StringLen(json);
   ArrayResize(data, len);
   for(int i=0; i<len; i++) data[i] = (char)StringGetCharacter(json, i);

   string headers = "Content-Type: application/json\r\n";
   headers += "Accept: application/json\r\n";
   headers += "Authorization: Bearer " + InpBearerToken + "\r\n";

   ResetLastError();
   int res = WebRequest("POST", InpApiUrl, headers, 1500, data, result, result_headers);
   if(res == -1)
   {
      Print("ERRO NUVEM RESULTADO: Falha ao enviar WebRequest. Código: ", GetLastError());
      return(false);
   }
   if(res >= 200 && res < 300)
   {
      Print("SUCESSO NUVEM: Resultado virtual enviado! key=", signalKey, " result=", resultNorm);
      return(true);
   }

   Print("ERRO NUVEM RESULTADO: Servidor retornou ", res, ". Resposta: ", CharArrayToString(result));
   return(false);
}

string _ResolveSignalFonte()
{
   return(_ResolveSignalFonteFrom(InpSignalFonte));
}

string _ResolveSignalFonteFrom(string fonte)
{
   string src = StringTrimLeft(StringTrimRight(fonte));
   if(StringLen(src) == 0) src = "brabo";
   return(src);
}

string _NormalizeDirection(string direction)
{
   string dir = _ToLower(StringTrimLeft(StringTrimRight(direction)));
   if(dir == "buy") dir = "call";
   if(dir == "sell") dir = "put";
   return(dir);
}

int _CurrentTfSeconds()
{
   int seconds = PeriodSeconds(_Period);
   if(seconds <= 0)
      seconds = MathMax(1, Period()) * 60;
   return(seconds);
}

string _BuildSignalKey(string symbol, string direction, string timeframe, datetime signalTs, datetime barTime)
{
   return("brabo_" + symbol + "_" + direction + "_" + timeframe + "_" + IntegerToString((int)signalTs) + "_" + IntegerToString((int)barTime));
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
//+------------------------------------------------------------------+
