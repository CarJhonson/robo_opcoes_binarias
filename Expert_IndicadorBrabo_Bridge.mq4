//+------------------------------------------------------------------+
//|                                Expert_IndicadorBrabo_Bridge.mq4  |
//|                                  Copyright 2024, GC Softwares    |
//|                                       https://gcsoftwares.com    |
//+------------------------------------------------------------------+
#property copyright "Copyright 2024, GC Softwares"
#property link      "https://gcsoftwares.com"
#property version   "1.10"
#property strict

//--- Parametros de Entrada
input string   InpApiUrl = "https://gcsoftwares.com/api/signals";
input string   InpBearerToken = "wcClv0vHJmGSXTuDBJOAJXMj7EKg0lDP9kVwKzu9KUAGp4o3IyjBGhXjWgGG66oC";
input bool     InpSendToCloud = true;                   // Enviar via POST para a Nuvem?
input bool     InpSaveToFile = false;                   // Salvar em arquivo local (para o robô local)?

input string   InpIndicatorName = "IndicadorBraboPro";  // Nome exato do indicador
input int      InpSignalBufferCall = 0;                 // Buffer de COMPRA
input int      InpSignalBufferPut = 1;                  // Buffer de VENDA
input int      InpPingInterval = 10;                    // Ping a cada 10s (apenas arquivo)
input bool     InpEnablePing = false;                   // Ativar/Desativar Pings locais

//--- Variaveis Globais
datetime lastSignalTime = 0;
datetime lastPingTime = 0;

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
         
         // Envio Local (Arquivo)
         if(InpSaveToFile) {
            SendLocalSignal(dir, "execute", false);
         }
         
         // Envio Nuvem (POST)
         if(InpSendToCloud) {
            SendCloudSignal(_Symbol, dir, tf);
         }
         
         lastSignalTime = Time[i];
         Print("EA Bridge: SINAL DETECTADO no candle ", i, " - ", dir);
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
   
   // Monta o JSON manualmente para garantir que não haja erros de conversão
   string json = "{\"symbol\":\"" + symbol + "\",\"direction\":\"" + direction + "\",\"timeframe\":\"" + timeframe + "\"}";
   
   // MT4: Convertemos para array de char SEM o terminador nulo \0 no final
   // O servidor Laravel pode falhar ao ler o JSON se houver um caractere nulo no final do corpo
   int len = StringLen(json);
   ArrayResize(data, len);
   for(int i=0; i<len; i++) data[i] = (char)StringGetCharacter(json, i);
   
   // Headers obrigatórios
   string headers = "Content-Type: application/json\r\n";
   headers += "Accept: application/json\r\n";
   headers += "Authorization: Bearer " + InpBearerToken + "\r\n";
   
   // WebRequest
   ResetLastError();
   int res = WebRequest("POST", InpApiUrl, headers, 1500, data, result, result_headers);
   
   if(res == -1)
   {
      int err = GetLastError();
      if(err == 4060) 
         Print("ERRO NUVEM: URL não autorizada. Adicione 'https://gcsoftwares.com' em Ferramentas -> Opções -> Experts -> Permitir WebRequest.");
      else
         Print("ERRO NUVEM: Falha ao enviar WebRequest. Código: ", err);
   }
   else if(res >= 200 && res < 300)
   {
      Print("SUCESSO NUVEM: Sinal enviado para o Painel! (", symbol, " ", direction, ")");
   }
   else
   {
      string response = CharArrayToString(result);
      Print("ERRO NUVEM: Servidor retornou ", res, ". Resposta: ", response);
      // Log do JSON enviado para conferência se o erro persistir
      if(res == 422) Print("JSON Enviado: ", json);
   }
}

//+------------------------------------------------------------------+
//| Envia o sinal via arquivo local (Para o robô na mesma máquina)   |
//+------------------------------------------------------------------+
void SendLocalSignal(string direction, string action, bool isPing=false)
{
   string json = "{\"symbol\":\"" + _Symbol + "\", \"direction\":\"" + direction + "\", \"action\":\"" + action + "\"}";
   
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
//+------------------------------------------------------------------+
