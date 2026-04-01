//+------------------------------------------------------------------+
//|                                Expert_IndicadorBrabo_Bridge.mq4  |
//|                                  Copyright 2024, TradingBot      |
//+------------------------------------------------------------------+
#property copyright "Copyright 2024, TradingBot"
#property version   "1.04"
#property strict

//--- Parametros de Entrada
input int      InpPingInterval = 10;                    // Ping a cada 10s
input bool     InpEnablePing = true;                    // Ativar/Desativar Pings
input string   InpIndicatorName = "IndicadorBraboPro";  // Nome exato do indicador
input int      InpSignalBufferCall = 0;                 // Buffer de COMPRA
input int      InpSignalBufferPut = 1;                  // Buffer de VENDA

//--- Variaveis Globais
datetime lastSignalTime = 0;
datetime lastPingTime = 0;

int OnInit()
{
   Print("EA Bridge MT4: Iniciado.");
   SendSignal("ping", "ping");
   return(INIT_SUCCEEDED);
}

void OnDeinit(const int reason) {}

void OnTick()
{
   // 1. Lógica de Ping
   if(InpEnablePing && TimeCurrent() - lastPingTime >= InpPingInterval)
   {
      SendSignal("ping", "ping", true); 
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
         string direction = isBuy ? "call" : "put";
         SendSignal(direction, "execute", false); 
         lastSignalTime = Time[i];
         Print("EA Bridge: SINAL DETECTADO no candle ", i, " - ", direction);
         break; // Processa um por tick
      }
   }
}

//+------------------------------------------------------------------+
//| Envia o sinal via arquivo (Solução para Erro 5200)               |
//+------------------------------------------------------------------+
void SendSignal(string direction, string action, bool isPing=false)
{
   string json = "{\"symbol\":\"" + _Symbol + "\", \"direction\":\"" + direction + "\", \"action\":\"" + action + "\"}";
   
   string filename;
   if(isPing) {
      filename = "ping_" + IntegerToString(WindowHandle(_Symbol, _Period)) + ".signal";
   } else {
      // USAMOS O PREFIXO 'trade_' PARA O ROBO DIFERENCIAR FACILMENTE
      filename = "trade_" + IntegerToString(GetTickCount()) + ".signal";
   }
   
   int handle = FileOpen(filename, FILE_WRITE|FILE_BIN);
   if(handle != INVALID_HANDLE) {
      FileWriteString(handle, json);
      FileClose(handle);
      if(!isPing) Print("EA Bridge: ARQUIVO GERADO: ", filename, " (", direction, ")");
   }
}
//+------------------------------------------------------------------+
