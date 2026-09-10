//+------------------------------------------------------------------+
//|                                     Pusher_IndicadorBrabo_Bridge.mq5 |
//|                                  Copyright 2024, GC Softwares    |
//|                                       https://gcsoftwares.com    |
//+------------------------------------------------------------------+
#property copyright "Copyright 2024, GC Softwares"
#property link      "https://gcsoftwares.com"
#property version   "1.05"
#property strict

//--- Parametros de Entrada
input string   InpApiUrl = "https://gcsoftwares.com/api/signals";
input string   InpBearerToken = "token_do_robo_client";
input string   InpIndicatorName = "IndicadorBraboPro";  // Nome exato do indicador (.ex5)
input int      InpSignalBufferCall = 0;                 // Buffer de COMPRA do indicador
input int      InpSignalBufferPut = 1;                  // Buffer de VENDA do indicador
input bool     InpEnableLogging = true;

//--- Variaveis Globais
datetime lastSignalTime = 0;

//+------------------------------------------------------------------+
//| Expert initialization function                                   |
//+------------------------------------------------------------------+
int OnInit()
{
   Print("Pusher Bridge: Expert iniciado monitorando ", InpIndicatorName);
   // Tenta carregar o indicador uma vez para validar se ele existe
   double val = iCustom(_Symbol, _Period, InpIndicatorName, InpSignalBufferCall, 0);
   if(val == EMPTY_VALUE && GetLastError() != 0)
   {
      Print("ERRO: Indicador '", InpIndicatorName, "' não encontrado ou falha ao carregar. Verifique o nome na pasta Indicators.");
   }
   return(INIT_SUCCEEDED);
}

//+------------------------------------------------------------------+
//| Expert tick function                                             |
//+------------------------------------------------------------------+
void OnTick()
{
   // 1. Lógica de Sinais do Indicador (Varre o candle atual e o anterior)
   // i=0 é o candle em formação, i=1 é o candle fechado
   for(int i=0; i<=1; i++) 
   {
      double buySignal = iCustom(_Symbol, _Period, InpIndicatorName, InpSignalBufferCall, i);
      double sellSignal = iCustom(_Symbol, _Period, InpIndicatorName, InpSignalBufferPut, i);
      
      // Verifica se o valor retornado pelo buffer não é vazio
      bool isBuy = (buySignal != 0 && buySignal != EMPTY_VALUE);
      bool isSell = (sellSignal != 0 && sellSignal != EMPTY_VALUE);
      
      // Pega o tempo do candle para evitar disparos repetidos no mesmo sinal
      datetime candleTime = (datetime)SeriesInfoInteger(_Symbol, _Period, SERIES_LASTBAR_DATE);
      if(i == 1) candleTime = (datetime)iTime(_Symbol, _Period, 1);

      if((isBuy || isSell) && lastSignalTime != candleTime)
      {
         string direction = isBuy ? "call" : "put";
         string tf = EnumToString(_Period);
         
         Print("Pusher Bridge: SINAL do '", InpIndicatorName, "' detectado: ", direction, " em ", tf);
         
         // Envia para o Pusher via API Laravel
         SendPusherSignal(_Symbol, direction, tf);
         
         lastSignalTime = candleTime;
         break; 
      }
   }
}

//+------------------------------------------------------------------+
//| Envia o sinal via POST HTTP para o Laravel                       |
//+------------------------------------------------------------------+
void SendPusherSignal(string symbol, string direction, string timeframe)
{
   char data[];
   char result[];
   string result_headers;
   
   // Monta o JSON conforme esperado pelo seu painel
   string json = "{\"symbol\":\"" + symbol + "\",\"direction\":\"" + direction + "\",\"timeframe\":\"" + timeframe + "\"}";
   StringToCharArray(json, data, 0, WHOLE_ARRAY, CP_UTF8);
   
   // Headers
   string headers = "Content-Type: application/json\r\n";
   headers += "Authorization: Bearer " + InpBearerToken + "\r\n";
   
   // WebRequest (POST)
   int res = WebRequest("POST", InpApiUrl, headers, 1500, data, result, result_headers);
   
   if(res == -1)
   {
      int err = GetLastError();
      if(err == 4060) 
         Print("Pusher Erro: URL não autorizada. Adicione 'https://gcsoftwares.com' nas Opções -> Expert Advisors -> Permitir WebRequest.");
      else
         Print("Pusher Erro ao enviar WebRequest. Erro: ", err);
   }
   else if(res >= 200 && res < 300)
   {
      if(InpEnableLogging) Print("Pusher Bridge: Sinal enviado para Nuvem! ", symbol, " ", direction);
   }
   else
   {
      Print("Pusher Bridge: Servidor retornou erro ", res, ". Resposta: ", CharArrayToString(result));
   }
}
//+------------------------------------------------------------------+
