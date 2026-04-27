//+------------------------------------------------------------------+
//|                                 Expert_IndicadorMEND_Bridge.mq4  |
//|                                  Copyright 2024, GC Softwares    |
//|                                       https://gcsoftwares.com    |
//+------------------------------------------------------------------+
#property copyright "Copyright 2024, GC Softwares"
#property link      "https://gcsoftwares.com"
#property version   "1.00"
#property strict

//--- Parametros de Entrada
input string   InpApiUrl = "https://gcsoftwares.com/api/signals";
input string   InpBearerToken = "wcClv0vHJmGSXTuDBJOAJXMj7EKg0lDP9kVwKzu9KUAGp4o3IyjBGhXjWgGG66oC";
input bool     InpSendToCloud = true;                   // Enviar via POST para a Nuvem?
input bool     InpSaveToFile = false;                   // Salvar em arquivo local (para o robo local)?

input string   InpIndicatorName = "INDICADOR DE REVERSAO"; // Nome exato do indicador MEND
input int      InpSignalBufferCall = 0;                    // Buffer de COMPRA
input int      InpSignalBufferPut = 1;                     // Buffer de VENDA
input bool     InpUseCompactICustom = true;                // Usa iCustom apenas com nome+buffer+shift
input bool     InpAutoDetectSignalBuffers = true;          // Descobre buffers de sinal automaticamente
input string   InpSignalSource = "samuel";                // Fonte enviada no JSON
input int      InpPingInterval = 10;                       // Ping a cada 10s (apenas arquivo)
input bool     InpEnablePing = false;                      // Ativar/Desativar Pings locais
input bool     InpLogBufferValues = false;                 // Loga os valores lidos dos buffers
input bool     InpDiscoverBuffers = false;                 // Varre buffers para descobrir quais acendem
input int      InpDiscoverMaxBuffers = 8;                  // Quantidade de buffers a testar na descoberta
input int      InpReadIntervalMs = 1000;                   // Intervalo minimo entre leituras do indicador
input int      InpProbeIntervalMs = 3000;                  // Intervalo minimo entre varreduras de descoberta

//--- Parametros internos do indicador MEND
// Mantidos fixos para evitar uma tela de inputs muito grande no Expert.
int      MEND_CFG_BACKTEST_BARS = 1000;
double   MEND_CFG_MAX_REVERSAO_PCT = 65.0;
int      MEND_CFG_BLOQUEIO_VELAS_MESMA_COR = 4;
bool     MEND_CFG_ENTRA_APOS_LOSS = false;
int      MEND_CFG_INTERVALO_ENTRE_ORDENS = 0;
bool     MEND_CFG_IMPORTA_FILTRO_TENDENCIA = false;
int      MEND_CFG_PERIODO_EMA = 80;
string   MEND_CFG_DESVIO_EMA = "EMA";
bool     MEND_CFG_COMBINER = true;
string   MEND_CFG_INDICATOR_NAME = "CANAL";
int      MEND_CFG_INDI_BUFFER_CALL = 3;
int      MEND_CFG_INDI_BUFFER_PUT = 2;
string   MEND_CFG_SIGNAL_TYPE = "IntraBar";
string   MEND_CFG_ICT1_TIMEFRAME = "current";
bool     MEND_CFG_COMBINER1 = false;
string   MEND_CFG_INDICATOR_NAME1 = "SETALOBO2";
int      MEND_CFG_INDI_BUFFER_CALL1 = 0;
int      MEND_CFG_INDI_BUFFER_PUT1 = 1;
string   MEND_CFG_SIGNAL_TYPE1 = "IntraBar";
string   MEND_CFG_ICT1_TIMEFRAME1 = "current";
bool     MEND_CFG_ALERTS_MESSAGE = false;
bool     MEND_CFG_ALERTS_SOUND = false;
string   MEND_CFG_SOUND_FILE_UP = "alert2.wav";
string   MEND_CFG_SOUND_FILE_DOWN = "alert2.wav";
string   MEND_CFG_ALERT_EMAIL_SUBJECT = "";
bool     MEND_CFG_SEND_PUSH_NOTIFICATION = false;
bool     MEND_CFG_HABILITAR_RSI = true;
bool     MEND_CFG_ATIVA_PAINEL = false;

//--- Variaveis Globais
datetime lastSignalTime = 0;
datetime lastPingTime = 0;
datetime lastProbeLogTime = 0;
string   lastProbeLogText = "";
uint     lastReadTickMs = 0;
uint     lastProbeTickMs = 0;
int      lastAutoCallBuffer = -1;
int      lastAutoPutBuffer = -1;

int OnInit()
{
   Print("EA Bridge MEND MT4: Iniciado.");
   Print("Indicador monitorado: ", InpIndicatorName, " | source=", InpSignalSource);
   Print("Modo iCustom: ", InpUseCompactICustom ? "compacto" : "completo");
   Print("Buffers de sinal: ", InpAutoDetectSignalBuffers ? "autodetectar" : "manual");
   if(InpSendToCloud) Print(">> Modo NUVEM Ativado: Enviando para ", InpApiUrl);
   if(InpSaveToFile)  Print(">> Modo LOCAL Ativado: Salvando arquivos .signal");

   return(INIT_SUCCEEDED);
}

void OnDeinit(const int reason) {}

bool _IsSignalValue(double value)
{
   if(value == EMPTY_VALUE) return(false);
   if(value == 0) return(false);
   return(true);
}

bool _ShouldRunByInterval(uint &lastRunTick, int intervalMs)
{
   uint nowTick = GetTickCount();
   if(intervalMs <= 0)
   {
      lastRunTick = nowTick;
      return(true);
   }

   if(lastRunTick != 0 && nowTick - lastRunTick < (uint)intervalMs)
      return(false);

   lastRunTick = nowTick;
   return(true);
}


bool _ClassifySignalCandidate(int bufferIndex, int shift, string &directionOut, double &valueOut, double &scoreOut)
{
   directionOut = "";
   valueOut = 0.0;
   scoreOut = 0.0;

   double value = _ReadIndicatorBuffer(bufferIndex, shift);
   if(!_IsSignalValue(value)) return(false);

   double candleHigh = High[shift];
   double candleLow = Low[shift];
   double candleRange = candleHigh - candleLow;
   if(candleRange <= 0) candleRange = Point * 20.0;

   // Linhas continuas do indicador costumam existir tambem na vela anterior.
   // Sinais em forma de seta normalmente aparecem de forma pontual.
   double previousValue = _ReadIndicatorBuffer(bufferIndex, shift + 1);
   if(_IsSignalValue(previousValue) && MathAbs(previousValue - value) <= (candleRange * 5.0))
      return(false);

   double edgeTolerance = MathMax(candleRange * 0.20, Point * 10.0);
   if(value <= (candleLow + edgeTolerance))
   {
      directionOut = "call";
      valueOut = value;
      scoreOut = MathAbs(candleLow - value);
      return(true);
   }
   if(value >= (candleHigh - edgeTolerance))
   {
      directionOut = "put";
      valueOut = value;
      scoreOut = MathAbs(value - candleHigh);
      return(true);
   }
   return(false);
}


void _ResolveSignalBuffersAuto(int shift, int &callBufferOut, double &callValueOut, int &putBufferOut, double &putValueOut)
{
   callBufferOut = -1;
   putBufferOut = -1;
   callValueOut = 0.0;
   putValueOut = 0.0;

   double bestCallScore = 0.0;
   double bestPutScore = 0.0;
   int maxBuffers = InpDiscoverMaxBuffers;
   if(maxBuffers <= 0) maxBuffers = 8;
   if(maxBuffers > 32) maxBuffers = 32;

   for(int buf=0; buf<maxBuffers; buf++)
   {
      string direction = "";
      double value = 0.0;
      double score = 0.0;
      if(!_ClassifySignalCandidate(buf, shift, direction, value, score))
         continue;

      if(direction == "call")
      {
         if(callBufferOut < 0 || score < bestCallScore)
         {
            callBufferOut = buf;
            callValueOut = value;
            bestCallScore = score;
         }
      }
      else if(direction == "put")
      {
         if(putBufferOut < 0 || score < bestPutScore)
         {
            putBufferOut = buf;
            putValueOut = value;
            bestPutScore = score;
         }
      }
   }

   if(callBufferOut >= 0 && callBufferOut != lastAutoCallBuffer)
   {
      lastAutoCallBuffer = callBufferOut;
      Print("EA Bridge MEND: buffer CALL autodetectado -> ", callBufferOut);
   }
   if(putBufferOut >= 0 && putBufferOut != lastAutoPutBuffer)
   {
      lastAutoPutBuffer = putBufferOut;
      Print("EA Bridge MEND: buffer PUT autodetectado -> ", putBufferOut);
   }
}

double _ReadIndicatorBuffer(int bufferIndex, int shift)
{
   if(InpUseCompactICustom)
   if(InpUseCompactICustom)
   {
      // Modo mais seguro para indicadores fechados: evita mismatch de assinatura
      // quando a lista real de parametros do indicador nao bate com a do bridge.
      return iCustom(
         _Symbol,
         _Period,
         InpIndicatorName,
         bufferIndex,
         shift
      );
   }

   return iCustom(
      _Symbol,
      _Period,
      InpIndicatorName,
      MEND_CFG_BACKTEST_BARS,
      MEND_CFG_MAX_REVERSAO_PCT,
      MEND_CFG_BLOQUEIO_VELAS_MESMA_COR,
      MEND_CFG_ENTRA_APOS_LOSS,
      MEND_CFG_INTERVALO_ENTRE_ORDENS,
      MEND_CFG_IMPORTA_FILTRO_TENDENCIA,
      MEND_CFG_PERIODO_EMA,
      MEND_CFG_DESVIO_EMA,
      MEND_CFG_COMBINER,
      MEND_CFG_INDICATOR_NAME,
      MEND_CFG_INDI_BUFFER_CALL,
      MEND_CFG_INDI_BUFFER_PUT,
      MEND_CFG_SIGNAL_TYPE,
      MEND_CFG_ICT1_TIMEFRAME,
      MEND_CFG_COMBINER1,
      MEND_CFG_INDICATOR_NAME1,
      MEND_CFG_INDI_BUFFER_CALL1,
      MEND_CFG_INDI_BUFFER_PUT1,
      MEND_CFG_SIGNAL_TYPE1,
      MEND_CFG_ICT1_TIMEFRAME1,
      MEND_CFG_ALERTS_MESSAGE,
      MEND_CFG_ALERTS_SOUND,
      MEND_CFG_SOUND_FILE_UP,
      MEND_CFG_SOUND_FILE_DOWN,
      MEND_CFG_ALERT_EMAIL_SUBJECT,
      MEND_CFG_SEND_PUSH_NOTIFICATION,
      MEND_CFG_HABILITAR_RSI,
      MEND_CFG_ATIVA_PAINEL,
      bufferIndex,
      shift
   );
}

void _ProbeIndicatorBuffers()
{
   if(!InpDiscoverBuffers) return;
   if(!_ShouldRunByInterval(lastProbeTickMs, InpProbeIntervalMs)) return;

   int maxBuffers = InpDiscoverMaxBuffers;
   if(maxBuffers <= 0) return;
   if(maxBuffers > 32) maxBuffers = 32;

   string summary = "";

   for(int shift=0; shift<=1; shift++)
   {
      string part = "";
      for(int buf=0; buf<maxBuffers; buf++)
      {
         double val = _ReadIndicatorBuffer(buf, shift);
         if(!_IsSignalValue(val)) continue;

         if(StringLen(part) > 0) part += ", ";
         part += "b" + IntegerToString(buf) + "=" + DoubleToString(val, 8);
      }

      if(StringLen(part) > 0)
      {
         if(StringLen(summary) > 0) summary += " | ";
         summary += "candle[" + IntegerToString(shift) + "] " + part;
      }
   }

   if(StringLen(summary) == 0) return;

   if(summary != lastProbeLogText || TimeCurrent() != lastProbeLogTime)
   {
      lastProbeLogText = summary;
      lastProbeLogTime = TimeCurrent();
      Print("EA Bridge MEND: descoberta de buffers -> ", summary);
   }
}

void OnTick()
{
   // 1. Lógica de Ping (Somente Local)
   if(InpEnablePing && InpSaveToFile && TimeCurrent() - lastPingTime >= InpPingInterval)
   {
      SendLocalSignal("ping", "ping", true);
      lastPingTime = TimeCurrent();
   }

   if(!_ShouldRunByInterval(lastReadTickMs, InpReadIntervalMs))
      return;

   _ProbeIndicatorBuffers();

   // 2. Lógica de Sinais do Indicador (Varre o candle atual e o anterior)
   for(int i=0; i<=1; i++)
   {
      int callBufferIndex = InpSignalBufferCall;
      int putBufferIndex = InpSignalBufferPut;
      double buySignal = 0.0;
      double sellSignal = 0.0;

      if(InpAutoDetectSignalBuffers)
      {
         _ResolveSignalBuffersAuto(i, callBufferIndex, buySignal, putBufferIndex, sellSignal);
      }
      else
      {
         buySignal = _ReadIndicatorBuffer(callBufferIndex, i);
         sellSignal = _ReadIndicatorBuffer(putBufferIndex, i);
      }

      if(InpLogBufferValues)
      {
         Print(
            "EA Bridge MEND: candle=", i,
            " buyBuffer[", callBufferIndex, "]=", DoubleToString(buySignal, 8),
            " sellBuffer[", putBufferIndex, "]=", DoubleToString(sellSignal, 8)
         );
      }

      bool isBuy = _IsSignalValue(buySignal);
      bool isSell = _IsSignalValue(sellSignal);

      if((isBuy || isSell) && lastSignalTime != Time[i])
      {
         string dir = isBuy ? "call" : "put";
         string tf = _GetTimeframeString();

         // Envio Local (Arquivo)
         if(InpSaveToFile)
         {
            SendLocalSignal(dir, "execute", false);
         }

         // Envio Nuvem (POST)
         if(InpSendToCloud)
         {
            SendCloudSignal(_Symbol, dir, tf);
         }

         lastSignalTime = Time[i];
         Print(
            "EA Bridge MEND: SINAL DETECTADO no candle ", i,
            " - ", dir,
            " | source=", InpSignalSource,
            " | callBuf=", callBufferIndex,
            " | putBuf=", putBufferIndex
         );
         break;
      }
   }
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
   char data[];
   char result[];
   string result_headers;

   string json =
      "{\"symbol\":\"" + symbol +
      "\",\"direction\":\"" + direction +
      "\",\"timeframe\":\"" + timeframe +
      "\",\"fonte\":\"" + InpSignalSource +
      "\"}";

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
         Print("ERRO NUVEM: URL nao autorizada. Adicione 'https://gcsoftwares.com' em Ferramentas -> Opcoes -> Experts -> Permitir WebRequest.");
      else
         Print("ERRO NUVEM: Falha ao enviar WebRequest. Codigo: ", err);
   }
   else if(res >= 200 && res < 300)
   {
      Print("SUCESSO NUVEM: Sinal enviado para o Painel! (", symbol, " ", direction, " | fonte=", InpSignalSource, ")");
   }
   else
   {
      string response = CharArrayToString(result);
      Print("ERRO NUVEM: Servidor retornou ", res, ". Resposta: ", response);
      if(res == 422) Print("JSON Enviado: ", json);
   }
}

//+------------------------------------------------------------------+
//| Envia o sinal via arquivo local (Para o robo na mesma maquina)   |
//+------------------------------------------------------------------+
void SendLocalSignal(string direction, string action, bool isPing=false)
{
   string json =
      "{\"symbol\":\"" + _Symbol +
      "\", \"direction\":\"" + direction +
      "\", \"action\":\"" + action +
      "\", \"fonte\":\"" + InpSignalSource +
      "\"}";

   string filename;
   if(isPing)
   {
      filename = "ping_" + IntegerToString(WindowHandle(_Symbol, _Period)) + ".signal";
   }
   else
   {
      filename = "trade_" + IntegerToString(GetTickCount()) + ".signal";
   }

   int handle = FileOpen(filename, FILE_WRITE|FILE_BIN);
   if(handle != INVALID_HANDLE)
   {
      FileWriteString(handle, json);
      FileClose(handle);
   }
   else
   {
      Print("ERRO LOCAL: Falha ao abrir arquivo de sinal. Codigo=", GetLastError());
   }
}
//+------------------------------------------------------------------+
