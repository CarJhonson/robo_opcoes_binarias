//+------------------------------------------------------------------+
//|                                Expert_IndicadorBrabo_Bridge.mq5  |
//|                                  Copyright 2024, TradingBot      |
//|                                             https://example.com  |
//+------------------------------------------------------------------+
#property copyright "Copyright 2024, TradingBot"
#property link      "https://example.com"
#property version   "1.00"
#property strict

//--- Input parameters
input string   InpServerUrl = "http://127.0.0.1:8080"; // URL do Servidor do Robô
input string   InpIndicatorName = "IndicadorBraboPro";  // Nome exato do indicador
input int      InpSignalBufferCall = 0;                 // Buffer de sinal de COMPRA (ajustar se necessário)
input int      InpSignalBufferPut = 1;                  // Buffer de sinal de VENDA (ajustar se necessário)

//--- Global variables
int handleIndicator;
datetime lastSignalTime = 0;

//+------------------------------------------------------------------+
//| Expert initialization function                                   |
//+------------------------------------------------------------------+
int OnInit()
{
   handleIndicator = iCustom(_Symbol, _Period, InpIndicatorName);
   if(handleIndicator == INVALID_HANDLE)
   {
      Print("Falha ao carregar indicador: ", InpIndicatorName);
      return(INIT_FAILED);
   }
   
   Print("EA Bridge MT5 -> Robô iniciado. URL: ", InpServerUrl);
   return(INIT_SUCCEEDED);
}

//+------------------------------------------------------------------+
//| Expert deinitialization function                                 |
//+------------------------------------------------------------------+
void OnDeinit(const int reason)
{
   IndicatorRelease(handleIndicator);
}

//+------------------------------------------------------------------+
//| Expert tick function                                             |
//+------------------------------------------------------------------+
void OnTick()
{
   // Verifica se é uma nova vela ou se o sinal apareceu
   double buySignal[];
   double sellSignal[];
   
   CopyBuffer(handleIndicator, InpSignalBufferCall, 0, 1, buySignal);
   CopyBuffer(handleIndicator, InpSignalBufferPut, 0, 1, sellSignal);
   
   datetime currentTime = iTime(_Symbol, _Period, 0);
   
   // Se houver sinal no buffer (geralmente diferente de EMPTY_VALUE ou 0)
   bool isBuy = (buySignal[0] != 0 && buySignal[0] != EMPTY_VALUE);
   bool isSell = (sellSignal[0] != 0 && sellSignal[0] != EMPTY_VALUE);
   
   if((isBuy || isSell) && lastSignalTime != currentTime)
   {
      string direction = isBuy ? "call" : "put";
      SendSignalToRobot(_Symbol, direction);
      lastSignalTime = currentTime;
   }
}

//+------------------------------------------------------------------+
//| Envia o sinal via HTTP POST para o Robô                          |
//+------------------------------------------------------------------+
void SendSignalToRobot(string symbol, string direction)
{
   char data[];
   char result[];
   string result_headers;
   string headers = "Content-Type: application/json\r\n";
   
   // Formata o JSON
   string json = StringFormat("{\"symbol\":\"%s\", \"direction\":\"%s\", \"action\":\"execute\"}", symbol, direction);
   StringToCharArray(json, data, 0, StringLen(json));
   
   int res = WebRequest("POST", InpServerUrl, headers, 500, data, result, result_headers);
   
   if(res == -1)
   {
      Print("Erro WebRequest: ", GetLastError());
      // Lembre-se de adicionar o URL nas opções do MT5 (Ferramentas -> Opções -> Expert Advisors -> Permitir WebRequest)
   }
   else
   {
      Print("Sinal enviado com sucesso: ", symbol, " ", direction);
   }
}
//+------------------------------------------------------------------+
