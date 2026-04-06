//+------------------------------------------------------------------+
//|                                              SignalForwarder.mq5 |
//|                                  Copyright 2024, GC Softwares    |
//|                                       https://gcsoftwares.com    |
//+------------------------------------------------------------------+
#property copyright "Copyright 2024, GC Softwares"
#property link      "https://gcsoftwares.com"
#property version   "1.00"
#property strict

//--- input parameters
input string   InpApiUrl = "https://gcsoftwares.com/api/signals";
input string   InpBearerToken = "token_do_robo_client";
input bool     InpEnableLogging = true;

//+------------------------------------------------------------------+
//| Expert initialization function                                   |
//+------------------------------------------------------------------+
int OnInit()
{
   Print("SignalForwarder: Expert iniciado.");
   return(INIT_SUCCEEDED);
}

//+------------------------------------------------------------------+
//| Expert deinitialization function                                 |
//+------------------------------------------------------------------+
void OnDeinit(const int reason)
{
   Print("SignalForwarder: Expert finalizado.");
}

//+------------------------------------------------------------------+
//| Trade event function                                             |
//+------------------------------------------------------------------+
void OnTrade()
{
   CheckAndSendLastTrade();
}

//+------------------------------------------------------------------+
//| OnTimer function (Opcional, se OnTrade falhar)                   |
//+------------------------------------------------------------------+
void OnTick()
{
   // Podemos usar OnTick para detectar mudanças de posição também
}

//+------------------------------------------------------------------+
//| Verifica a última ordem e envia se for nova                      |
//+------------------------------------------------------------------+
void CheckAndSendLastTrade()
{
   if(!HistorySelect(TimeCurrent()-60, TimeCurrent())) return;
   
   uint total = HistoryDealsTotal();
   if(total == 0) return;
   
   // Pega o último deal (negociação)
   ulong ticket = HistoryDealGetTicket(total - 1);
   if(ticket <= 0) return;
   
   // Verifica se é uma entrada de posição (DEAL_ENTRY_IN)
   long entry = HistoryDealGetInteger(ticket, DEAL_ENTRY);
   if(entry != DEAL_ENTRY_IN) return;
   
   // Evita enviar o mesmo ticket várias vezes (controle simples via static)
   static ulong last_sent_ticket = 0;
   if(ticket == last_sent_ticket) return;
   last_sent_ticket = ticket;
   
   string symbol = HistoryDealGetString(ticket, DEAL_SYMBOL);
   long type = HistoryDealGetInteger(ticket, DEAL_TYPE);
   string direction = (type == DEAL_TYPE_BUY) ? "BUY" : "SELL";
   
   // Timeframe atual
   string tf = EnumToString(Period());
   
   SendSignal(symbol, direction, tf);
}

//+------------------------------------------------------------------+
//| Envia o sinal via POST HTTP                                      |
//+------------------------------------------------------------------+
void SendSignal(string symbol, string direction, string timeframe)
{
   char data[];
   char result[];
   string result_headers;
   
   // Monta o JSON
   string json = "{\"symbol\":\"" + symbol + "\",\"direction\":\"" + direction + "\",\"timeframe\":\"" + timeframe + "\"}";
   StringToCharArray(json, data, 0, WHOLE_ARRAY, CP_UTF8);
   
   // Headers
   string headers = "Content-Type: application/json\r\n";
   headers += "Authorization: Bearer " + InpBearerToken + "\r\n";
   
   // WebRequest
   int res = WebRequest("POST", InpApiUrl, headers, 1000, data, result, result_headers);
   
   if(res == -1)
   {
      int err = GetLastError();
      if(err == 4060) 
         Print("SignalForwarder Erro: URL não autorizada. Adicione 'https://gcsoftwares.com' nas Opções -> Expert Advisors -> Permitir WebRequest.");
      else
         Print("SignalForwarder Erro ao enviar WebRequest. Erro: ", err);
   }
   else if(res >= 200 && res < 300)
   {
      if(InpEnableLogging) Print("SignalForwarder: Sinal enviado com sucesso! ", symbol, " ", direction);
   }
   else
   {
      Print("SignalForwarder: Servidor retornou erro ", res, ". Resposta: ", CharArrayToString(result));
   }
}
//+------------------------------------------------------------------+
