//+------------------------------------------------------------------+
//|                                        EA_OrderBlock_Para_OB.mq5 |
//|  Monitoramento OB puro — sem ordens Forex                        |
//|  Placar OB Binaria + Gerenciamento simulado (payoff 80%)          |
//+------------------------------------------------------------------+
#property strict
#property version   "1.10"
#property description "EA somente para testar Order Block estilo binario."
#property description "Detecta toque no meio da OB e avalia a vela de entrada."
#property description "Nao envia ordens. Requer indicador Supply and Demand OB no grafico."

input group "=== Estrategia OB ==="
input bool   OperarCompras                = true;   // Monitorar order blocks de compra (+OB)
input bool   OperarVendas                 = true;   // Monitorar order blocks de venda (-OB)
input int    ToleranciaToquePontos        = 30;     // Tolerancia para detectar toque no meio (pontos)
input bool   UmaOperacaoPorBloco          = true;   // Apenas 1 sinal por order block
input bool   UmaOperacaoPorCandle         = true;   // Apenas 1 sinal por candle
input bool   ApenasBlocoMaisRecente       = true;   // Usar somente o bloco mais recente no sinal
input bool   UmaDirecaoPorVez             = true;   // Nao misturar compra e venda no mesmo momento
input bool   ExigirAproximacaoCorreta     = true;   // Preco deve vir da direcao certa antes do toque
input bool   InvalidarSeRomperCaixa       = true;   // Ignorar bloco se preco romper a caixa antes
input bool   ObBinariaUsarCorDaVela       = false;  // false=fechamento vs meio OB | true=cor da vela

input group "=== Marcadores no Grafico ==="
input bool   MarcarResultadoNoGrafico     = true;   // Seta verde (win) / vermelha (loss) na vela
input int    MarkadorOffsetPontos         = 80;     // Distancia acima do topo da vela (pontos)
input bool   DesenharLinhaPrecoEntrada    = true;   // Linha horizontal no preco exato de entrada
input int    LinhaEntradaEspessura        = 2;      // Espessura da linha de entrada
input int    MaxLinhasEntradaNoGrafico    = 30;     // Max linhas no grafico (0 = ilimitado)
input bool   ApagarLinhasAoRemoverEa      = false;  // Apagar linhas quando remover a EA

input group "=== Backtest Historico (Velas) ==="
input bool   AtivarBacktestHistorico      = true;   // Simular OB nas ultimas N velas
input int    BacktestVelasHistorico       = 800;    // Quantidade de velas para analisar
input bool   BacktestMarcarVelas          = true;   // Desenhar WIN/LOSS nas velas do backtest
input int    BacktestMaxMarcadores        = 200;    // Limite de marcadores historicos no grafico

input group "=== Alertas (Entrada OB) ==="
input bool   AtivarAlertasOb              = true;   // Alertar ao detectar toque no meio da OB
input bool   AlertaPopup                  = true;   // Popup na tela (Alert)
input bool   AlertaSom                     = true;   // Tocar som
input bool   AlertaPush                    = true;   // Push no celular (app MT5)
input bool   AlertaNoTestador              = false;  // Alertas tambem no backtest (pode travar)
input bool   AlertaSomenteJanelaHorario    = false;  // true=somente 18h-20h BRT (mesma janela banca)
input string AlertaSomArquivo              = "alert.wav"; // Arquivo em MetaQuotes/Terminal/Sounds

input group "=== Indicador ==="
input string PrefixoObjetosIndicador      = "BoxiOB"; // Prefixo dos objetos desenhados no grafico
input bool   UsarOrderBlockInterna        = true;   // Monitorar order blocks Internal
input bool   UsarOrderBlockSwing          = false;  // Monitorar order blocks Swing
input bool   CarregarIndicadorAutomatico  = false;  // Carregar indicador automaticamente no grafico
input bool   LimparMemoriaNoTestador      = true;   // Resetar blocos ja sinalizados no testador

input group "=== Diagnostico ==="
input bool   AtivarLogDiagnostico         = true;   // Mostrar motivos no Diario (Experts)
input bool   LogAguardandoSomentePorCandle= true;   // Log "aguardando toque" 1x por candle

input group "=== Exportacao (Testador) ==="
input bool   ExportarCsvAutomatico        = true;   // Exportar CSV ao final do backtest
input string PrefixoArquivoCsv            = "EA_OB_sinais"; // Nome base do arquivo CSV

input group "=== Painel / Copy Trader (Nuvem) ==="
input bool   InpEnviarSinalPainel         = true;   // Enviar sinal OB (execute) ao painel
input bool   InpEnviarResultadoVirtual    = true;   // Enviar resultado virtual (win/loss/draw)
input string InpApiUrl                      = "https://gcsoftwares.com/api/signals";
input string InpBearerToken                 = "wcClv0vHJmGSXTuDBJOAJXMj7EKg0lDP9kVwKzu9KUAGp4o3IyjBGhXjWgGG66oC";
input string InpRobotId                     = "demo";
input string InpSignalFonte                 = "order_block";
input double InpVirtualPayoutPercent        = 80.0;   // Payout % usado no profit_estimate virtual
input bool   InpEnviarStakeNoSinal          = true;   // Envia stake simulada (gerenciamento OB)
input bool   InpPainelVerboseLog            = true;   // Log detalhado das requisicoes HTTP
input bool   InpPainelNoTestador            = false;  // Enviar ao painel tambem no Strategy Tester

input group "=== Gerenciamento OB (Monitor / Placar) ==="
input bool   AtivarGerenciamentoOb        = true;   // Simular gerenciamento OB no placar
input double BancaInicialOb               = 500.0;  // Banca inicial de cada ciclo (R$)
input double MetaBancaOb                  = 5000.0; // Meta da banca para resetar ciclo (R$)
input double PercentualPrimeiraMaoBanca   = 10.0;   // 1a mao = % da banca atual (ex: 10% de 500 = 50)
input bool   UsarLimiteDiasGerenciamento  = false;  // true=limite em dias | false=ate meta ou zerar
input int    DiasGerenciamentoOb          = 6;      // Dias do ciclo (somente se limite dias ON)
input bool   UsarLimiteOperacoesPorDia    = true;   // Limitar entradas na banca por dia
input int    OperacoesPorDiaOb            = 4;      // Maximo de entradas na banca por dia
input bool   GerenciamentoSomenteJanela   = true;   // true=so conta banca na janela abaixo
input int    HoraInicioBrasilia           = 18;     // Inicio da janela (horario Brasilia)
input int    HoraFimBrasilia              = 20;     // Fim da janela (horario Brasilia, exclusivo)
input int    FusoHorarioBrasilia          = -3;     // Offset GMT para Brasilia (UTC-3)
input double PayoffObPercent              = 80.0;   // Payout OB simulado (% sobre a entrada)

enum ENUM_SKIP_REASON
{
   SKIP_READY = 0,   
   SKIP_BUY_DISABLED,
   SKIP_SELL_DISABLED,
   SKIP_ALREADY_TRADED,
   SKIP_INVALIDATED,
   SKIP_NO_TOUCH,
   SKIP_NO_APPROACH,
   SKIP_ONE_PER_BAR,
   SKIP_NOT_NEWEST,
   SKIP_OPPOSITE_DIRECTION,
   SKIP_PENDING_SIGNAL
};

int      g_indicator_handle = INVALID_HANDLE;
bool     g_warned_no_blocks = false;
datetime g_last_waiting_log_bar = 0;
datetime g_last_signal_bar = 0;
bool     g_last_signal_is_buy = false;
ulong    g_next_signal_id = 1;
bool     g_csv_exported = false;
string   g_marker_prefix = "EAOB_Tick_";
string   g_marker_label_prefix = "EAOB_Lbl_";
string   g_entry_line_prefix = "EAOB_Entry_";
string   g_entry_tag_prefix = "EAOB_EntryTag_";
string   g_marker_vline_prefix = "EAOB_VLine_";
string   g_marker_result_prefix = "EAOB_Result_";
string   g_hist_marker_prefix = "EAOB_HistTick_";
string   g_hist_label_prefix = "EAOB_HistLbl_";
string   g_hist_result_prefix = "EAOB_HistResult_";
string   g_hist_vline_prefix = "EAOB_HistVLine_";
string   g_last_entry_line_name = "";
long     g_chart_id = 0;

int      g_hist_verde = 0;
int      g_hist_vermelha = 0;
int      g_hist_doji = 0;
int      g_hist_total_sinais = 0;
int      g_hist_velas_analisadas = 0;
bool     g_hist_backtest_done = false;
ulong    g_hist_signal_base = 900000000;

struct SBlockLogState
{
   string key;
   int    last_reason;
};

struct SOrderBlock
{
   string   key;
   bool     is_buy;
   double   middle;
   double   top;
   double   bottom;
   datetime created;
   bool     traded;
};

struct SPendingBinaryCheck
{
   ulong    signal_id;
   datetime entry_bar_time;
   double   middle_ob;
   bool     is_buy;
   string   block_key;
   string   signal_key;
   int      signal_ts;
   bool     panel_signal_sent;
};

struct SObSignalRecord
{
   ulong    signal_id;
   string   block_key;
   string   tipo;
   datetime entry_bar_time;
   datetime resolve_time;
   double   middle_ob;
   double   candle_open;
   double   candle_close;
   string   resultado;
   double   diff_pts;
   double   ger_stake;
   double   ger_profit;
   double   ger_banca_depois;
};

SBlockLogState      g_log_states[];
SOrderBlock         g_blocks[];
string              g_traded_keys[];
SPendingBinaryCheck g_pending_binary[];
SObSignalRecord     g_closed_signals[];

int    g_ob_verde = 0;
int    g_ob_vermelha = 0;
int    g_ob_doji = 0;

double g_ger_primeira_mao = 0.0;
double g_ger_proxima_entrada = 0.0;
double g_ger_banca = 0.0;
int    g_ger_ops_hoje = 0;
int    g_ger_wins_ciclo = 0;
int    g_ger_losses_ciclo = 0;
int    g_ger_ops_ciclo = 0;
int    g_ger_dias_ciclo = 0;
int    g_ger_ciclo_inicio_key = 0;
int    g_ger_ultimo_dia_key = 0;
int    g_ger_metas_atingidas = 0;
int    g_ger_bancas_zeradas = 0;
int    g_ger_ops_contadas = 0;
int    g_ger_sinais_fora_janela = 0;
ulong  g_ger_processed_ids[];

double g_last_ger_stake = 0.0;
double g_last_ger_profit = 0.0;

//+------------------------------------------------------------------+
bool IsTesterRun()
{
   return (bool)MQLInfoInteger(MQL_TESTER);
}

//+------------------------------------------------------------------+
bool LoadIndicatorOnChart()
{
   if(!CarregarIndicadorAutomatico)
      return false;

   if(g_indicator_handle != INVALID_HANDLE)
      return true;

   g_indicator_handle = iCustom(_Symbol, _Period,
                                "Market\\Supply and Demand Order Blocks MT5",
                                0, 500, 1, true, 5, 1,
                                (color)16087345, (color)8420599, 2, 127,
                                false, false, 5, 1,
                                (color)13387800, (color)3352754, 0, 127,
                                50, 0, 1, 2, 1, 3, 1, 0,
                                true, false, false, false,
                                "buy.wav", "sell.wav");

   if(g_indicator_handle == INVALID_HANDLE)
   {
      Print("AVISO: nao foi possivel carregar o indicador automaticamente.");
      return false;
   }

   ChartIndicatorAdd(0, 0, g_indicator_handle);
   Print("Indicador carregado automaticamente no grafico.");
   return true;
}

//+------------------------------------------------------------------+
int OnInit()
{
   ArrayResize(g_blocks, 0);
   ArrayResize(g_traded_keys, 0);
   ArrayResize(g_pending_binary, 0);
   ArrayResize(g_closed_signals, 0);
   ArrayResize(g_log_states, 0);
   ArrayResize(g_ger_processed_ids, 0);

   g_next_signal_id = 1;
   g_last_signal_bar = 0;
   g_warned_no_blocks = false;
   g_csv_exported = false;

   ResetObPlacar();
   ResetGerenciamentoOb();

   g_hist_backtest_done = false;
   g_hist_verde = 0;
   g_hist_vermelha = 0;
   g_hist_doji = 0;
   g_hist_total_sinais = 0;
   g_hist_velas_analisadas = 0;

   if(IsTesterRun() && LimparMemoriaNoTestador)
      DeleteEaChartObjects(true);

   if(LimparMemoriaNoTestador && IsTesterRun())
      ClearTradedMemory();
   else
      LoadTradedKeys();

   LoadIndicatorOnChart();
   g_chart_id = ChartID();
   EventSetTimer(2);

   ScanOrderBlocks();
   if(AtivarBacktestHistorico && ArraySize(g_blocks) > 0)
      RunHistoricalBacktest();

   Print("EA OrderBlock Para OB iniciada em ", _Symbol, " ", EnumToString(_Period),
         IsTesterRun() ? " [TESTER - SEM ORDENS FOREX]" : "",
         (InpEnviarSinalPainel ? " | PAINEL ON" : " | PAINEL OFF"));

   return(INIT_SUCCEEDED);
}

//+------------------------------------------------------------------+
string TrimPanelText(const string value)
{
   string s = value;
   StringTrimLeft(s);
   StringTrimRight(s);
   return s;
}

//+------------------------------------------------------------------+
string NormalizeSymbolForPanel(const string symbol)
{
   string s = TrimPanelText(symbol);
   int dot = StringFind(s, ".");
   if(dot > 0)
      s = StringSubstr(s, 0, dot);
   int n = StringLen(s);
   if(n > 1)
   {
      int last = StringGetCharacter(s, n - 1);
      if(last == 'm' || last == 'M')
         s = StringSubstr(s, 0, n - 1);
   }
   return s;
}

//+------------------------------------------------------------------+
string PanelTimeframeString()
{
   return EnumToString(_Period);
}

//+------------------------------------------------------------------+
string PanelDirection(const bool is_buy)
{
   return is_buy ? "call" : "put";
}

//+------------------------------------------------------------------+
string BuildObSignalKey(const bool is_buy,const datetime entry_bar_time,const ulong signal_id)
{
   string sym = NormalizeSymbolForPanel(_Symbol);
   string dir = PanelDirection(is_buy);
   string tf  = PanelTimeframeString();
   return "ob_" + sym + "_" + dir + "_" + tf + "_" +
          IntegerToString((int)entry_bar_time) + "_" +
          IntegerToString((long)signal_id);
}

//+------------------------------------------------------------------+
bool PanelHttpAllowed()
{
   if(!InpEnviarSinalPainel && !InpEnviarResultadoVirtual)
      return false;
   if(IsTesterRun() && !InpPainelNoTestador)
      return false;
   return true;
}

//+------------------------------------------------------------------+
bool PostPanelJson(const string json,const string request_label)
{
   char data[];
   char result[];
   string result_headers = "";
   int len = StringLen(json);
   ArrayResize(data, len);
   for(int i = 0; i < len; i++)
      data[i] = (char)StringGetCharacter(json, i);

   string headers = "Content-Type: application/json\r\n";
   headers += "Accept: application/json\r\n";
   string token = TrimPanelText(InpBearerToken);
   if(StringLen(token) > 0)
      headers += "Authorization: Bearer " + token + "\r\n";
   string rid = TrimPanelText(InpRobotId);
   if(StringLen(rid) > 0)
      headers += "X-Robot-Id: " + rid + "\r\n";
   headers += "X-Client: mt5-order-block-ob\r\n";

   if(InpPainelVerboseLog)
      Print("[OB Painel] ", request_label, " req: ", json);

   ResetLastError();
   int status = WebRequest("POST", InpApiUrl, headers, 5000, data, result, result_headers);
   string response = CharArrayToString(result);

   if(status == -1)
   {
      int err = GetLastError();
      if(err == 4060 || err == 4014)
         Print("[OB Painel] URL nao autorizada. Adicione 'https://gcsoftwares.com' em Ferramentas -> Opcoes -> Experts -> Permitir WebRequest.");
      else
         Print("[OB Painel] Falha HTTP err=", err, " url=", InpApiUrl);
      return false;
   }

   if(status >= 200 && status < 300)
   {
      if(InpPainelVerboseLog)
         Print("[OB Painel] ", request_label, " OK HTTP ", status, " resp=", response);
      return true;
   }

   Print("[OB Painel] ", request_label, " HTTP ", status, " resp=", response);
   return false;
}

//+------------------------------------------------------------------+
double PanelSuggestedStake()
{
   if(!InpEnviarStakeNoSinal || !AtivarGerenciamentoOb)
      return 0.0;

   double stake = g_ger_proxima_entrada;
   if(stake <= 0.0)
      stake = g_ger_primeira_mao;
   if(stake <= 0.0 && BancaInicialOb > 0.0 && PercentualPrimeiraMaoBanca > 0.0)
      stake = NormalizeDouble(BancaInicialOb * PercentualPrimeiraMaoBanca / 100.0, 2);

   return MathMax(0.0, stake);
}

//+------------------------------------------------------------------+
bool SendObSignalToPanel(const SOrderBlock &block,const ulong signal_id,
                         const datetime entry_bar_time,const string signal_key,
                         const int signal_ts)
{
   if(!InpEnviarSinalPainel || !PanelHttpAllowed())
      return false;

   string sym = NormalizeSymbolForPanel(_Symbol);
   string dir = PanelDirection(block.is_buy);
   string tf  = PanelTimeframeString();
   string fonte = TrimPanelText(InpSignalFonte);
   if(StringLen(fonte) <= 0)
      fonte = "order_block";

   string json = "{";
   string rid = TrimPanelText(InpRobotId);
   if(StringLen(rid) > 0)
      json += "\"robot_id\":\"" + rid + "\",";
   json += "\"symbol\":\"" + sym + "\"";
   json += ",\"direction\":\"" + dir + "\"";
   json += ",\"timeframe\":\"" + tf + "\"";
   json += ",\"timestamp\":" + IntegerToString(signal_ts);
   json += ",\"ts\":" + IntegerToString(signal_ts);
   json += ",\"action\":\"execute\"";
   json += ",\"fonte\":\"" + fonte + "\"";
   json += ",\"signal_source\":\"" + fonte + "\"";
   json += ",\"source\":\"metatrader\"";
   json += ",\"origin\":\"order_block_ob\"";
   json += ",\"event\":\"signal\"";
   json += ",\"signal_key\":\"" + signal_key + "\"";
   json += ",\"pattern\":\"order_block\"";
   json += ",\"mode\":\"ob\"";
   json += ",\"level_price\":" + DoubleToString(block.middle, _Digits);
   json += ",\"touch_bar_ts\":" + IntegerToString((int)entry_bar_time);
   json += ",\"ob_block_key\":\"" + block.key + "\"";
   json += ",\"ob_signal_id\":" + IntegerToString((long)signal_id);
   json += ",\"ob_kind\":\"" + (block.is_buy ? "buy_ob" : "sell_ob") + "\"";

   double stake = PanelSuggestedStake();
   if(stake > 0.0)
   {
      json += ",\"stake\":" + DoubleToString(stake, 2);
      json += ",\"stake_value\":" + DoubleToString(stake, 2);
   }

   json += "}";

   bool ok = PostPanelJson(json, "Sinal OB");
   if(ok)
   {
      Print("[OB Painel] Sinal enviado: ", sym, " ", dir, " @ ",
            DoubleToString(block.middle, _Digits),
            " signal_key=", signal_key);
   }
   return ok;
}

//+------------------------------------------------------------------+
string PanelResultFromOb(const string resultado_ob)
{
   if(resultado_ob == "VERDE")
      return "win";
   if(resultado_ob == "VERMELHA")
      return "loss";
   return "draw";
}

//+------------------------------------------------------------------+
double PanelProfitEstimate(const string panel_result)
{
   double payout = MathMax(1.0, MathMin(99.0, InpVirtualPayoutPercent)) / 100.0;
   if(panel_result == "win")
      return payout;
   if(panel_result == "loss")
      return -1.0;
   return 0.0;
}

//+------------------------------------------------------------------+
bool SendObVirtualResultToPanel(const SPendingBinaryCheck &pending,
                                const string resultado_ob,
                                const double candle_close,
                                const double stake_used,
                                const double profit_money)
{
   if(!InpEnviarResultadoVirtual || !PanelHttpAllowed())
      return false;
   if(StringLen(pending.signal_key) <= 0)
      return false;

   string panel_result = PanelResultFromOb(resultado_ob);
   string sym = NormalizeSymbolForPanel(_Symbol);
   string dir = PanelDirection(pending.is_buy);
   string tf  = PanelTimeframeString();
   string fonte = TrimPanelText(InpSignalFonte);
   if(StringLen(fonte) <= 0)
      fonte = "order_block";

   double profit_estimate = PanelProfitEstimate(panel_result);
   if(stake_used > 0.0 && profit_money != 0.0)
      profit_estimate = profit_money / stake_used;

   string result_label = panel_result;
   if(panel_result == "win")
      result_label = "WIN";
   else if(panel_result == "loss")
      result_label = "LOSS";
   else
      result_label = "DRAW";

   string json = "{";
   string rid = TrimPanelText(InpRobotId);
   if(StringLen(rid) > 0)
      json += "\"robot_id\":\"" + rid + "\",";
   json += "\"symbol\":\"" + sym + "\"";
   json += ",\"direction\":\"" + dir + "\"";
   json += ",\"timeframe\":\"" + tf + "\"";
   json += ",\"timestamp\":" + IntegerToString(pending.signal_ts);
   json += ",\"ts\":" + IntegerToString(pending.signal_ts);
   json += ",\"event\":\"signal_result\"";
   json += ",\"signal_key\":\"" + pending.signal_key + "\"";
   json += ",\"result\":\"" + panel_result + "\"";
   json += ",\"effective_result\":\"" + panel_result + "\"";
   json += ",\"result_label\":\"" + result_label + "\"";
   json += ",\"profit_estimate\":" + DoubleToString(profit_estimate, 4);
   json += ",\"close_price\":" + DoubleToString(candle_close, _Digits);
   json += ",\"resolved_ts\":" + IntegerToString((int)TimeCurrent());
   json += ",\"fonte\":\"" + fonte + "\"";
   json += ",\"signal_source\":\"" + fonte + "\"";
   json += ",\"source\":\"metatrader\"";
   json += ",\"origin\":\"order_block_ob\"";
   json += ",\"result_source\":\"ob_virtual\"";
   json += ",\"effective_result_source\":\"ob_virtual\"";
   json += ",\"virtual\":true";
   json += ",\"pattern\":\"order_block\"";
   json += ",\"ob_block_key\":\"" + pending.block_key + "\"";
   json += ",\"ob_signal_id\":" + IntegerToString((long)pending.signal_id);
   json += ",\"ob_result_raw\":\"" + resultado_ob + "\"";

   if(stake_used > 0.0)
   {
      json += ",\"stake_used\":" + DoubleToString(stake_used, 2);
      json += ",\"stake\":" + DoubleToString(stake_used, 2);
   }
   if(profit_money != 0.0 || panel_result == "win" || panel_result == "loss")
      json += ",\"trade_profit\":" + DoubleToString(profit_money, 4);

   json += "}";

   bool ok = PostPanelJson(json, "Resultado virtual OB");
   if(ok)
   {
      Print("[OB Painel] Resultado virtual: ", sym, " ", dir,
            " => ", panel_result,
            " signal_key=", pending.signal_key,
            " close=", DoubleToString(candle_close, _Digits));
   }
   return ok;
}

//+------------------------------------------------------------------+
void OnDeinit(const int reason)
{
   ExportCsvIfNeeded();
   EventKillTimer();
   Comment("");

   if(g_indicator_handle != INVALID_HANDLE)
   {
      IndicatorRelease(g_indicator_handle);
      g_indicator_handle = INVALID_HANDLE;
   }

   if(ApagarLinhasAoRemoverEa)
      DeleteEaChartObjects(true);
   else
      DeleteHistoricalMarkers();
}

//+------------------------------------------------------------------+
void OnTesterDeinit()
{
   ExportCsvIfNeeded();
}

//+------------------------------------------------------------------+
void OnTimer()
{
   ScanOrderBlocks();

   if(!IsTesterRun() && MarcarResultadoNoGrafico)
      EnsureResultMarkersVisible();

   if(AtivarBacktestHistorico && !g_hist_backtest_done && ArraySize(g_blocks) > 0)
      RunHistoricalBacktest();

   if(ArraySize(g_blocks) == 0 && !g_warned_no_blocks)
   {
      g_warned_no_blocks = true;
      Print("AVISO: nenhuma Order Block encontrada ainda. ",
            "Confirme se o indicador esta no grafico (aba Indicadores no testador).");
   }
}

//+------------------------------------------------------------------+
void OnTick()
{
   ScanOrderBlocks();
   CheckObSignals();
   ProcessBinaryCandleChecks();
   UpdatePanel();
}

//+------------------------------------------------------------------+
void ResetObPlacar()
{
   g_ob_verde = 0;
   g_ob_vermelha = 0;
   g_ob_doji = 0;
}

//+------------------------------------------------------------------+
double NormalizePrice(const double price)
{
   return NormalizeDouble(price, _Digits);
}

//+------------------------------------------------------------------+
bool IsBuyPrefix(const string prefix)
{
   return(StringFind(prefix, "+OB") >= 0);
}

//+------------------------------------------------------------------+
string BlockKindFromName(const string name)
{
   if(StringFind(name, " Internal ") >= 0)
      return "Internal";
   if(StringFind(name, " Swing ") >= 0)
      return "Swing";
   return "";
}

//+------------------------------------------------------------------+
bool BlockKindEnabled(const string kind)
{
   if(kind == "Internal")
      return UsarOrderBlockInterna;
   if(kind == "Swing")
      return UsarOrderBlockSwing;
   return false;
}

//+------------------------------------------------------------------+
bool ParseBlockObjectName(const string name,string &prefix_out,string &kind_out,int &id_out)
{
   prefix_out = "";
   kind_out   = "";
   id_out     = -1;

   if(StringFind(name, PrefixoObjetosIndicador) != 0)
      return false;

   int internal_pos = StringFind(name, " Internal ");
   int swing_pos    = StringFind(name, " Swing ");
   int kind_pos = -1;

   if(internal_pos > 0)
   {
      kind_pos = internal_pos;
      kind_out = "Internal";
   }
   else if(swing_pos > 0)
   {
      kind_pos = swing_pos;
      kind_out = "Swing";
   }
   else
      return false;

   prefix_out = StringSubstr(name, 0, kind_pos);
   string id_text = StringSubstr(name, kind_pos + StringLen(kind_out) + 2);
   id_out = (int)StringToInteger(id_text);
   return(id_out >= 0);
}

//+------------------------------------------------------------------+
double ObjectLinePrice(const string name)
{
   if(ObjectFind(0, name) < 0)
      return EMPTY_VALUE;

   return NormalizePrice(ObjectGetDouble(0, name, OBJPROP_PRICE, 0));
}

//+------------------------------------------------------------------+
bool BuildBlockFromId(const string prefix,const string kind,const int id,SOrderBlock &block)
{
   string suffix = kind + " " + IntegerToString(id);
   string middle_name = prefix + " iMiddle " + IntegerToString(id);
   string extrem_name = prefix + " iExtrem " + IntegerToString(id);
   string supres_name = prefix + " iSupRes " + IntegerToString(id);
   string box_name    = prefix + " " + suffix;

   double middle = ObjectLinePrice(middle_name);
   double extrem = ObjectLinePrice(extrem_name);
   double supres = ObjectLinePrice(supres_name);

   if(middle == EMPTY_VALUE || extrem == EMPTY_VALUE || supres == EMPTY_VALUE)
      return false;

   block.key     = prefix + " " + suffix;
   block.is_buy  = IsBuyPrefix(prefix);
   block.middle  = middle;
   block.top     = MathMax(extrem, supres);
   block.bottom  = MathMin(extrem, supres);
   block.created = (datetime)ObjectGetInteger(0, box_name, OBJPROP_TIME, 0);
   block.traded  = IsKeyTraded(block.key);
   return true;
}

//+------------------------------------------------------------------+
int FindBlockIndex(const string key)
{
   for(int i = 0; i < ArraySize(g_blocks); i++)
   {
      if(g_blocks[i].key == key)
         return i;
   }
   return -1;
}

//+------------------------------------------------------------------+
void ScanOrderBlocks()
{
   int total = ObjectsTotal(0, 0, -1);

   for(int i = 0; i < total; i++)
   {
      string name = ObjectName(0, i);
      string prefix;
      string kind;
      int id;

      if(!ParseBlockObjectName(name, prefix, kind, id))
         continue;

      if(!BlockKindEnabled(kind))
         continue;

      SOrderBlock block;
      if(!BuildBlockFromId(prefix, kind, id, block))
         continue;

      int index = FindBlockIndex(block.key);
      if(index < 0)
      {
         int size = ArraySize(g_blocks);
         ArrayResize(g_blocks, size + 1);
         g_blocks[size] = block;

         if(AtivarLogDiagnostico)
         {
            Print("Nova OB monitorada: ", block.key,
                  " | meio=", DoubleToString(block.middle, _Digits),
                  " | topo=", DoubleToString(block.top, _Digits),
                  " | base=", DoubleToString(block.bottom, _Digits));
         }
      }
      else
      {
         g_blocks[index].middle = block.middle;
         g_blocks[index].top    = block.top;
         g_blocks[index].bottom = block.bottom;
         g_blocks[index].traded = g_blocks[index].traded || IsKeyTraded(block.key);
      }
   }
}

//+------------------------------------------------------------------+
string GlobalKey(const string block_key)
{
   return "EAOBPARA_" + _Symbol + "_" + IntegerToString(_Period) + "_" + block_key;
}

//+------------------------------------------------------------------+
bool IsKeyTraded(const string key)
{
   for(int i = 0; i < ArraySize(g_traded_keys); i++)
   {
      if(g_traded_keys[i] == key)
         return true;
   }
   return false;
}

//+------------------------------------------------------------------+
void MarkKeyTraded(const string key)
{
   if(IsKeyTraded(key))
      return;

   int size = ArraySize(g_traded_keys);
   ArrayResize(g_traded_keys, size + 1);
   g_traded_keys[size] = key;

   if(IsTesterRun() && LimparMemoriaNoTestador)
      return;

   GlobalVariableSet(GlobalKey(key), (double)TimeCurrent());
}

//+------------------------------------------------------------------+
void LoadTradedKeys()
{
   ArrayResize(g_traded_keys, 0);

   if(IsTesterRun() && LimparMemoriaNoTestador)
      return;

   string prefix = "EAOBPARA_" + _Symbol + "_" + IntegerToString(_Period) + "_";
   int total = GlobalVariablesTotal();

   for(int i = total - 1; i >= 0; i--)
   {
      string gv_name = GlobalVariableName(i);
      if(StringFind(gv_name, prefix) != 0)
         continue;

      string key = StringSubstr(gv_name, StringLen(prefix));
      int size = ArraySize(g_traded_keys);
      ArrayResize(g_traded_keys, size + 1);
      g_traded_keys[size] = key;
   }
}

//+------------------------------------------------------------------+
void ClearTradedMemory()
{
   string prefix = "EAOBPARA_" + _Symbol + "_" + IntegerToString(_Period) + "_";
   int total = GlobalVariablesTotal();

   for(int i = total - 1; i >= 0; i--)
   {
      string gv_name = GlobalVariableName(i);
      if(StringFind(gv_name, prefix) == 0)
         GlobalVariableDel(gv_name);
   }

   ArrayResize(g_traded_keys, 0);
}

//+------------------------------------------------------------------+
bool BlockInvalidated(const SOrderBlock &block)
{
   if(!InvalidarSeRomperCaixa)
      return false;

   double bid = SymbolInfoDouble(_Symbol, SYMBOL_BID);

   if(block.is_buy)
      return (bid < block.bottom);

   return (bid > block.top);
}

//+------------------------------------------------------------------+
bool MiddleWasTouched(const SOrderBlock &block,bool &touched_now,bool &touched_prev)
{
   double tolerance = ToleranciaToquePontos * _Point;
   double high0 = iHigh(_Symbol, _Period, 0);
   double low0  = iLow(_Symbol, _Period, 0);
   double high1 = iHigh(_Symbol, _Period, 1);
   double low1  = iLow(_Symbol, _Period, 1);

   touched_now  = (low0 <= block.middle + tolerance && high0 >= block.middle - tolerance);
   touched_prev = (low1 <= block.middle + tolerance && high1 >= block.middle - tolerance);
   return (touched_now || touched_prev);
}

//+------------------------------------------------------------------+
bool HasValidApproach(const SOrderBlock &block)
{
   if(!ExigirAproximacaoCorreta)
      return true;

   double tolerance = ToleranciaToquePontos * _Point;
   double high0 = iHigh(_Symbol, _Period, 0);
   double low0  = iLow(_Symbol, _Period, 0);
   double high1 = iHigh(_Symbol, _Period, 1);
   double low1  = iLow(_Symbol, _Period, 1);

   if(block.is_buy)
   {
      double ref_high = MathMax(high0, high1);
      return (ref_high > block.middle + tolerance);
   }

   double ref_low = MathMin(low0, low1);
   return (ref_low < block.middle - tolerance);
}

//+------------------------------------------------------------------+
bool IsKeyInArray(const string &keys[],const string key)
{
   for(int i = 0; i < ArraySize(keys); i++)
   {
      if(keys[i] == key)
         return true;
   }
   return false;
}

//+------------------------------------------------------------------+
void MarkKeyInArray(string &keys[],const string key)
{
   if(IsKeyInArray(keys, key))
      return;

   int size = ArraySize(keys);
   ArrayResize(keys, size + 1);
   keys[size] = key;
}

//+------------------------------------------------------------------+
bool BlockInvalidatedBeforeShift(const SOrderBlock &block,const int shift)
{
   if(!InvalidarSeRomperCaixa)
      return false;

   int bars = Bars(_Symbol, _Period);
   for(int s = shift; s < bars; s++)
   {
      datetime t = iTime(_Symbol, _Period, s);
      if(t < block.created)
         break;

      double low  = iLow(_Symbol, _Period, s);
      double high = iHigh(_Symbol, _Period, s);

      if(block.is_buy && low < block.bottom)
         return true;

      if(!block.is_buy && high > block.top)
         return true;
   }

   return false;
}

//+------------------------------------------------------------------+
bool MiddleWasTouchedAtShift(const SOrderBlock &block,const int shift,
                             bool &touched_now,bool &touched_prev)
{
   double tolerance = ToleranciaToquePontos * _Point;
   double high0 = iHigh(_Symbol, _Period, shift);
   double low0  = iLow(_Symbol, _Period, shift);
   double high1 = iHigh(_Symbol, _Period, shift + 1);
   double low1  = iLow(_Symbol, _Period, shift + 1);

   touched_now  = (low0 <= block.middle + tolerance && high0 >= block.middle - tolerance);
   touched_prev = (low1 <= block.middle + tolerance && high1 >= block.middle - tolerance);
   return (touched_now || touched_prev);
}

//+------------------------------------------------------------------+
bool HasValidApproachAtShift(const SOrderBlock &block,const int shift)
{
   if(!ExigirAproximacaoCorreta)
      return true;

   double tolerance = ToleranciaToquePontos * _Point;
   double high0 = iHigh(_Symbol, _Period, shift);
   double low0  = iLow(_Symbol, _Period, shift);
   double high1 = iHigh(_Symbol, _Period, shift + 1);
   double low1  = iLow(_Symbol, _Period, shift + 1);

   if(block.is_buy)
   {
      double ref_high = MathMax(high0, high1);
      return (ref_high > block.middle + tolerance);
   }

   double ref_low = MathMin(low0, low1);
   return (ref_low < block.middle - tolerance);
}

//+------------------------------------------------------------------+
ENUM_SKIP_REASON EvaluateBlockAtShift(const SOrderBlock &block,const int shift,
                                      string &details,const string &hist_traded[])
{
   details = "";

   if(block.is_buy && !OperarCompras)
      return SKIP_BUY_DISABLED;

   if(!block.is_buy && !OperarVendas)
      return SKIP_SELL_DISABLED;

   if(UmaOperacaoPorBloco && IsKeyInArray(hist_traded, block.key))
      return SKIP_ALREADY_TRADED;

   datetime bar_time = iTime(_Symbol, _Period, shift);
   if(block.created > bar_time)
      return SKIP_NO_TOUCH;

   if(BlockInvalidatedBeforeShift(block, shift))
      return SKIP_INVALIDATED;

   bool touched_now = false;
   bool touched_prev = false;
   if(!MiddleWasTouchedAtShift(block, shift, touched_now, touched_prev))
      return SKIP_NO_TOUCH;

   if(!HasValidApproachAtShift(block, shift))
      return SKIP_NO_APPROACH;

   return SKIP_READY;
}

//+------------------------------------------------------------------+
string HistMarkerName(const ulong signal_id)
{
   return g_hist_marker_prefix + IntegerToString((long)signal_id);
}

//+------------------------------------------------------------------+
string HistMarkerLabelName(const ulong signal_id)
{
   return g_hist_label_prefix + IntegerToString((long)signal_id);
}

//+------------------------------------------------------------------+
string HistResultTextName(const ulong signal_id)
{
   return g_hist_result_prefix + IntegerToString((long)signal_id);
}

//+------------------------------------------------------------------+
string HistVLineName(const ulong signal_id)
{
   return g_hist_vline_prefix + IntegerToString((long)signal_id);
}

//+------------------------------------------------------------------+
void DeleteHistoricalMarkers()
{
   long chart = EAChartId();
   int total = ObjectsTotal(chart, 0, -1);

   for(int i = total - 1; i >= 0; i--)
   {
      string name = ObjectName(chart, i, 0, -1);
      if(StringFind(name, "EAOB_Hist") == 0)
         ObjectDelete(chart, name);
   }
}

//+------------------------------------------------------------------+
void DrawHistoricalResultMarker(const ulong signal_id,const datetime entry_bar_time,
                                const int bar_shift,const bool is_buy,const bool is_win)
{
   if(!MarcarResultadoNoGrafico || bar_shift < 0)
      return;

   long chart = EAChartId();
   string name = HistMarkerName(signal_id);
   string label_name = HistMarkerLabelName(signal_id);
   string result_name = HistResultTextName(signal_id);
   string vline_name = HistVLineName(signal_id);

   ObjectDelete(chart, name);
   ObjectDelete(chart, label_name);
   ObjectDelete(chart, result_name);
   ObjectDelete(chart, vline_name);

   double bar_high = iHigh(_Symbol, _Period, bar_shift);
   double bar_low  = iLow(_Symbol, _Period, bar_shift);
   double offset = MathMax(MarkadorOffsetPontos, 10) * _Point;
   double arrow_price = is_win ? (bar_high + offset) : (bar_low - offset);
   double label_price = bar_high + offset * 1.2;
   double body_mid = (bar_high + bar_low) * 0.5;
   string dir_tag = is_buy ? "C" : "V";
   string result_tag = is_win ? "WIN" : "LOSS";

   if(ObjectCreate(chart, vline_name, OBJ_VLINE, 0, entry_bar_time, 0))
   {
      ObjectSetInteger(chart, vline_name, OBJPROP_COLOR, is_win ? clrDarkGreen : clrMaroon);
      ObjectSetInteger(chart, vline_name, OBJPROP_STYLE, STYLE_DOT);
      ObjectSetInteger(chart, vline_name, OBJPROP_WIDTH, 1);
      ObjectSetInteger(chart, vline_name, OBJPROP_SELECTABLE, false);
      ObjectSetInteger(chart, vline_name, OBJPROP_BACK, true);
      ObjectSetInteger(chart, vline_name, OBJPROP_ZORDER, 500);
   }

   if(!ObjectCreate(chart, name, OBJ_ARROW, 0, entry_bar_time, arrow_price))
      return;

   ObjectSetInteger(chart, name, OBJPROP_ARROWCODE, is_win ? 241 : 242);
   ObjectSetInteger(chart, name, OBJPROP_COLOR, is_win ? clrDarkGreen : clrMaroon);
   ObjectSetInteger(chart, name, OBJPROP_WIDTH, 2);
   ObjectSetInteger(chart, name, OBJPROP_ANCHOR, is_win ? ANCHOR_BOTTOM : ANCHOR_TOP);
   ObjectSetInteger(chart, name, OBJPROP_SELECTABLE, false);
   ObjectSetInteger(chart, name, OBJPROP_HIDDEN, false);
   ObjectSetInteger(chart, name, OBJPROP_BACK, true);
   ObjectSetInteger(chart, name, OBJPROP_ZORDER, 501);
   ObjectSetString(chart, name, OBJPROP_TOOLTIP,
                   "HIST " + result_tag + " " + dir_tag + " | shift=" + IntegerToString(bar_shift));

   if(ObjectCreate(chart, result_name, OBJ_TEXT, 0, entry_bar_time, body_mid))
   {
      ObjectSetString(chart, result_name, OBJPROP_TEXT, result_tag + " " + dir_tag);
      ObjectSetInteger(chart, result_name, OBJPROP_COLOR, is_win ? clrDarkGreen : clrMaroon);
      ObjectSetInteger(chart, result_name, OBJPROP_FONTSIZE, 9);
      ObjectSetString(chart, result_name, OBJPROP_FONT, "Arial");
      ObjectSetInteger(chart, result_name, OBJPROP_ANCHOR, ANCHOR_CENTER);
      ObjectSetInteger(chart, result_name, OBJPROP_SELECTABLE, false);
      ObjectSetInteger(chart, result_name, OBJPROP_HIDDEN, false);
      ObjectSetInteger(chart, result_name, OBJPROP_BACK, true);
      ObjectSetInteger(chart, result_name, OBJPROP_ZORDER, 502);
   }

   if(ObjectCreate(chart, label_name, OBJ_TEXT, 0, entry_bar_time, label_price))
   {
      ObjectSetString(chart, label_name, OBJPROP_TEXT, "H");
      ObjectSetInteger(chart, label_name, OBJPROP_COLOR, clrGray);
      ObjectSetInteger(chart, label_name, OBJPROP_FONTSIZE, 8);
      ObjectSetString(chart, label_name, OBJPROP_FONT, "Arial");
      ObjectSetInteger(chart, label_name, OBJPROP_ANCHOR, ANCHOR_LOWER);
      ObjectSetInteger(chart, label_name, OBJPROP_SELECTABLE, false);
      ObjectSetInteger(chart, label_name, OBJPROP_HIDDEN, false);
      ObjectSetInteger(chart, label_name, OBJPROP_BACK, true);
      ObjectSetInteger(chart, label_name, OBJPROP_ZORDER, 502);
   }
}

//+------------------------------------------------------------------+
void RunHistoricalBacktest()
{
   if(!AtivarBacktestHistorico || g_hist_backtest_done)
      return;

   int bars_total = Bars(_Symbol, _Period);
   int max_shift = MathMin(BacktestVelasHistorico, bars_total - 2);
   if(max_shift < 1)
   {
      g_hist_backtest_done = true;
      return;
   }

   if(ArraySize(g_blocks) == 0)
      return;

   DeleteHistoricalMarkers();

   g_hist_verde = 0;
   g_hist_vermelha = 0;
   g_hist_doji = 0;
   g_hist_total_sinais = 0;
   g_hist_velas_analisadas = max_shift;

   string hist_traded[];
   ArrayResize(hist_traded, 0);
   datetime last_signal_bar_hist = 0;
   int markers_drawn = 0;

   for(int shift = max_shift; shift >= 1; shift--)
   {
      datetime bar_time = iTime(_Symbol, _Period, shift);

      if(UmaOperacaoPorCandle && last_signal_bar_hist == bar_time)
         continue;

      int ready_buy[];
      int ready_sell[];
      ArrayResize(ready_buy, 0);
      ArrayResize(ready_sell, 0);

      for(int i = 0; i < ArraySize(g_blocks); i++)
      {
         SOrderBlock block = g_blocks[i];
         string details = "";
         ENUM_SKIP_REASON reason = EvaluateBlockAtShift(block, shift, details, hist_traded);

         if(reason == SKIP_READY)
         {
            if(block.is_buy)
            {
               int size = ArraySize(ready_buy);
               ArrayResize(ready_buy, size + 1);
               ready_buy[size] = i;
            }
            else
            {
               int size = ArraySize(ready_sell);
               ArrayResize(ready_sell, size + 1);
               ready_sell[size] = i;
            }
         }
      }

      int candidates[];
      ArrayResize(candidates, 0);

      if(OperarCompras && ArraySize(ready_buy) > 0)
      {
         int best_buy = SelectBestReadyIndex(ready_buy, ArraySize(ready_buy));
         if(best_buy >= 0)
         {
            int size = ArraySize(candidates);
            ArrayResize(candidates, size + 1);
            candidates[size] = best_buy;
         }
      }

      if(OperarVendas && ArraySize(ready_sell) > 0)
      {
         int best_sell = SelectBestReadyIndex(ready_sell, ArraySize(ready_sell));
         if(best_sell >= 0)
         {
            if(ArraySize(candidates) == 0)
            {
               ArrayResize(candidates, 1);
               candidates[0] = best_sell;
            }
            else if(!UmaDirecaoPorVez)
            {
               int size = ArraySize(candidates);
               ArrayResize(candidates, size + 1);
               candidates[size] = best_sell;
            }
         }
      }

      if(ArraySize(candidates) == 0)
         continue;

      int signal_index = candidates[0];
      if(ArraySize(candidates) > 1)
      {
         int best_id = BlockIdFromKey(g_blocks[candidates[0]].key);
         signal_index = candidates[0];
         for(int c = 1; c < ArraySize(candidates); c++)
         {
            int id = BlockIdFromKey(g_blocks[candidates[c]].key);
            if(id > best_id)
            {
               best_id = id;
               signal_index = candidates[c];
            }
         }
      }

      for(int c = 0; c < ArraySize(candidates); c++)
      {
         int idx = candidates[c];
         SOrderBlock block = g_blocks[idx];

         if(ApenasBlocoMaisRecente && idx != signal_index)
            continue;

         if(UmaOperacaoPorBloco)
            MarkKeyInArray(hist_traded, block.key);

         last_signal_bar_hist = bar_time;

         double candle_open  = iOpen(_Symbol, _Period, shift);
         double candle_close = iClose(_Symbol, _Period, shift);
         string resultado;

         if(IsBinaryDoji(block.is_buy, block.middle, candle_open, candle_close))
         {
            g_hist_doji++;
            resultado = "DOJI";
         }
         else if(EvaluateBinaryCandleFavor(block.is_buy, block.middle, candle_open, candle_close))
         {
            g_hist_verde++;
            resultado = "VERDE";
         }
         else
         {
            g_hist_vermelha++;
            resultado = "VERMELHA";
         }

         g_hist_total_sinais++;

         if(BacktestMarcarVelas && MarcarResultadoNoGrafico &&
            markers_drawn < BacktestMaxMarcadores &&
            (resultado == "VERDE" || resultado == "VERMELHA"))
         {
            ulong hist_id = g_hist_signal_base + (ulong)shift;
            DrawHistoricalResultMarker(hist_id, bar_time, shift, block.is_buy, resultado == "VERDE");
            markers_drawn++;
         }

         break;
      }
   }

   double acerto = 0.0;
   if(g_hist_verde + g_hist_vermelha > 0)
      acerto = 100.0 * g_hist_verde / (g_hist_verde + g_hist_vermelha);

   Print("Backtest historico (", max_shift, " velas): TAKE=", g_hist_verde,
         " | LOSS=", g_hist_vermelha,
         " | DOJI=", g_hist_doji,
         " | Acerto=", DoubleToString(acerto, 1), "%",
         " | Marcadores=", markers_drawn);

   g_hist_backtest_done = true;
   ChartRedraw(EAChartId());
}

//+------------------------------------------------------------------+
string SkipReasonText(const ENUM_SKIP_REASON reason)
{
   switch(reason)
   {
      case SKIP_READY:              return "PRONTO PARA SINAL";
      case SKIP_BUY_DISABLED:       return "COMPRA DESABILITADA";
      case SKIP_SELL_DISABLED:      return "VENDA DESABILITADA";
      case SKIP_ALREADY_TRADED:     return "JA SINALIZADO";
      case SKIP_INVALIDATED:        return "INVALIDADO (rompeu a caixa)";
      case SKIP_NO_TOUCH:           return "AGUARDANDO TOQUE NO MEIO";
      case SKIP_NO_APPROACH:        return "TOQUE SEM APPROACH VALIDO";
      case SKIP_ONE_PER_BAR:        return "JA SINALIZOU NESTE CANDLE";
      case SKIP_NOT_NEWEST:         return "BLOCO MAIS ANTIGO (ignorado)";
      case SKIP_OPPOSITE_DIRECTION:   return "DIRECAO OPOSTA ATIVA";
      case SKIP_PENDING_SIGNAL:     return "SINAL PENDENTE AGUARDANDO VELA";
      default:                      return "DESCONHECIDO";
   }
}

//+------------------------------------------------------------------+
bool ShouldLogWaitingStatus()
{
   if(!LogAguardandoSomentePorCandle)
      return true;

   datetime bar = iTime(_Symbol, _Period, 0);
   if(bar == g_last_waiting_log_bar)
      return false;

   g_last_waiting_log_bar = bar;
   return true;
}

//+------------------------------------------------------------------+
int FindLogStateIndex(const string key)
{
   for(int i = 0; i < ArraySize(g_log_states); i++)
   {
      if(g_log_states[i].key == key)
         return i;
   }
   return -1;
}

//+------------------------------------------------------------------+
void LogBlockSkip(const SOrderBlock &block,const ENUM_SKIP_REASON reason,const string details="")
{
   if(!AtivarLogDiagnostico)
      return;

   if(reason == SKIP_NO_TOUCH && !ShouldLogWaitingStatus())
      return;

   if(reason == SKIP_ALREADY_TRADED)
      return;

   int index = FindLogStateIndex(block.key);
   if(index >= 0 && g_log_states[index].last_reason == (int)reason)
      return;

   if(index < 0)
   {
      int size = ArraySize(g_log_states);
      ArrayResize(g_log_states, size + 1);
      g_log_states[size].key = block.key;
      g_log_states[size].last_reason = (int)reason;
   }
   else
   {
      g_log_states[index].last_reason = (int)reason;
   }

   double bid = SymbolInfoDouble(_Symbol, SYMBOL_BID);
   Print("[DEBUG] ", block.key, " | ", SkipReasonText(reason),
         " | meio=", DoubleToString(block.middle, _Digits),
         " | bid=", DoubleToString(bid, _Digits),
         (details != "" ? " | " + details : ""));
}

//+------------------------------------------------------------------+
ENUM_SKIP_REASON EvaluateBlock(const SOrderBlock &block,string &details)
{
   details = "";

   if(block.is_buy && !OperarCompras)
      return SKIP_BUY_DISABLED;

   if(!block.is_buy && !OperarVendas)
      return SKIP_SELL_DISABLED;

   if(UmaOperacaoPorBloco && (block.traded || IsKeyTraded(block.key)))
      return SKIP_ALREADY_TRADED;

   if(BlockInvalidated(block))
   {
      double bid = SymbolInfoDouble(_Symbol, SYMBOL_BID);
      if(block.is_buy)
         details = "bid abaixo da base " + DoubleToString(block.bottom, _Digits);
      else
         details = "bid acima do topo " + DoubleToString(block.top, _Digits);
      return SKIP_INVALIDATED;
   }

   bool touched_now = false;
   bool touched_prev = false;
   if(!MiddleWasTouched(block, touched_now, touched_prev))
   {
      double bid = SymbolInfoDouble(_Symbol, SYMBOL_BID);
      double distance_points = MathAbs(bid - block.middle) / _Point;
      details = "distancia ao meio=" + DoubleToString(distance_points, 0) + " pts";
      return SKIP_NO_TOUCH;
   }

   if(!HasValidApproach(block))
   {
      if(block.is_buy)
         details = "precisa descer de cima e tocar o meio";
      else
         details = "precisa subir de baixo e tocar o meio";
      return SKIP_NO_APPROACH;
   }

   return SKIP_READY;
}

//+------------------------------------------------------------------+
int BlockIdFromKey(const string key)
{
   int last_space = -1;
   for(int i = StringLen(key) - 1; i >= 0; i--)
   {
      if(StringGetCharacter(key, i) == ' ')
      {
         last_space = i;
         break;
      }
   }

   if(last_space < 0)
      return -1;

   return (int)StringToInteger(StringSubstr(key, last_space + 1));
}

//+------------------------------------------------------------------+
int SelectBestReadyIndex(int &ready_indices[],const int ready_count)
{
   if(ready_count <= 0)
      return -1;

   int best_index = ready_indices[0];
   int best_id = BlockIdFromKey(g_blocks[best_index].key);

   for(int i = 1; i < ready_count; i++)
   {
      int idx = ready_indices[i];
      int id = BlockIdFromKey(g_blocks[idx].key);
      if(id > best_id)
      {
         best_id = id;
         best_index = idx;
      }
   }

   return best_index;
}

//+------------------------------------------------------------------+
bool HasPendingBinary()
{
   return (ArraySize(g_pending_binary) > 0);
}

//+------------------------------------------------------------------+
bool HasPendingOppositeDirection(const bool is_buy)
{
   for(int i = 0; i < ArraySize(g_pending_binary); i++)
   {
      if(g_pending_binary[i].is_buy != is_buy)
         return true;
   }
   return false;
}

//+------------------------------------------------------------------+
void RegisterBinaryCandleCheck(const ulong signal_id,const double middle_ob,
                               const bool is_buy,const string block_key,
                               const string signal_key,const int signal_ts,
                               const bool panel_signal_sent)
{
   SPendingBinaryCheck pending;
   pending.signal_id = signal_id;
   pending.entry_bar_time = iTime(_Symbol, _Period, 0);
   pending.middle_ob = middle_ob;
   pending.is_buy = is_buy;
   pending.block_key = block_key;
   pending.signal_key = signal_key;
   pending.signal_ts = signal_ts;
   pending.panel_signal_sent = panel_signal_sent;

   int size = ArraySize(g_pending_binary);
   ArrayResize(g_pending_binary, size + 1);
   g_pending_binary[size] = pending;
}

//+------------------------------------------------------------------+
bool RegisterObSignal(SOrderBlock &block)
{
   ulong signal_id = g_next_signal_id++;
   block.traded = true;
   MarkKeyTraded(block.key);
   g_last_signal_bar = iTime(_Symbol, _Period, 0);
   g_last_signal_is_buy = block.is_buy;

   datetime entry_bar_time = g_last_signal_bar;
   int signal_ts = (int)entry_bar_time;
   string signal_key = BuildObSignalKey(block.is_buy, entry_bar_time, signal_id);
   bool panel_ok = SendObSignalToPanel(block, signal_id, entry_bar_time, signal_key, signal_ts);

   RegisterBinaryCandleCheck(signal_id, block.middle, block.is_buy, block.key,
                             signal_key, signal_ts, panel_ok);
   SendObEntryAlert(block, signal_id, g_last_signal_bar);
   DrawEntryPriceLine(signal_id, block, g_last_signal_bar);

   Print("Sinal OB registrado: ", block.key,
         " | ", (block.is_buy ? "COMPRA" : "VENDA"),
         " | meio=", DoubleToString(block.middle, _Digits),
         " | vela=", TimeToString(g_last_signal_bar, TIME_DATE | TIME_MINUTES),
         " | id=", signal_id,
         (panel_ok ? " | painel=OK" : ""));

   return true;
}

//+------------------------------------------------------------------+
int ObExpiryMinutes()
{
   long seconds = PeriodSeconds(_Period);
   if(seconds <= 0)
      return 1;

   int minutes = (int)(seconds / 60);
   if(minutes < 1)
      minutes = 1;

   return minutes;
}

//+------------------------------------------------------------------+
void SendObEntryAlert(const SOrderBlock &block,const ulong signal_id,
                      const datetime entry_bar_time)
{
   if(!AtivarAlertasOb)
      return;

   if(IsTesterRun() && !AlertaNoTestador)
      return;

   if(AlertaSomenteJanelaHorario && !IsWithinGerenciamentoWindow(entry_bar_time))
      return;

   string direcao = block.is_buy ? "COMPRA" : "VENDA";
   string preco   = DoubleToString(block.middle, _Digits);
   int exp_min    = ObExpiryMinutes();

   string msg = "OB " + direcao + " | " + _Symbol + " " + EnumToString(_Period) +
                " @ " + preco +
                " | exp " + IntegerToString(exp_min) + "min" +
                " | BRT " + BrasiliaTimeText(entry_bar_time);

   if(AlertaPopup)
      Alert(msg);

   if(AlertaSom)
   {
      if(StringLen(AlertaSomArquivo) > 0)
         PlaySound(AlertaSomArquivo);
   }

   if(AlertaPush)
   {
      if(!SendNotification(msg))
      {
         if(AtivarLogDiagnostico)
         {
            Print("AVISO: Push nao enviado. Configure em Ferramentas > Opcoes > Notificacoes ",
                  "(MetaQuotes ID no app MT5 celular).");
         }
      }
   }

   if(AtivarLogDiagnostico)
      Print("[ALERTA OB] ", msg, " | ", block.key, " | id=", signal_id);
}

//+------------------------------------------------------------------+
void CheckObSignals()
{
   if(UmaOperacaoPorCandle && g_last_signal_bar == iTime(_Symbol, _Period, 0))
      return;

   if(HasPendingBinary() && UmaDirecaoPorVez)
      return;

   int ready_buy[];
   int ready_sell[];
   ArrayResize(ready_buy, 0);
   ArrayResize(ready_sell, 0);

   for(int i = 0; i < ArraySize(g_blocks); i++)
   {
      SOrderBlock block = g_blocks[i];
      string details = "";
      ENUM_SKIP_REASON reason = EvaluateBlock(block, details);

      if(reason == SKIP_READY)
      {
         if(block.is_buy)
         {
            int size = ArraySize(ready_buy);
            ArrayResize(ready_buy, size + 1);
            ready_buy[size] = i;
         }
         else
         {
            int size = ArraySize(ready_sell);
            ArrayResize(ready_sell, size + 1);
            ready_sell[size] = i;
         }
      }
      else if(reason != SKIP_NO_TOUCH)
      {
         LogBlockSkip(block, reason, details);
      }
   }

   int candidates[];
   ArrayResize(candidates, 0);

   if(OperarCompras && ArraySize(ready_buy) > 0)
   {
      int best_buy = SelectBestReadyIndex(ready_buy, ArraySize(ready_buy));
      if(best_buy >= 0)
      {
         int size = ArraySize(candidates);
         ArrayResize(candidates, size + 1);
         candidates[size] = best_buy;
      }
   }

   if(OperarVendas && ArraySize(ready_sell) > 0)
   {
      int best_sell = SelectBestReadyIndex(ready_sell, ArraySize(ready_sell));
      if(best_sell >= 0)
      {
         if(ArraySize(candidates) == 0)
         {
            ArrayResize(candidates, 1);
            candidates[0] = best_sell;
         }
         else if(!UmaDirecaoPorVez)
         {
            int size = ArraySize(candidates);
            ArrayResize(candidates, size + 1);
            candidates[size] = best_sell;
         }
      }
   }

   if(ArraySize(candidates) == 0)
      return;

   int signal_index = candidates[0];
   if(ArraySize(candidates) > 1)
   {
      int best_id = BlockIdFromKey(g_blocks[candidates[0]].key);
      signal_index = candidates[0];
      for(int i = 1; i < ArraySize(candidates); i++)
      {
         int id = BlockIdFromKey(g_blocks[candidates[i]].key);
         if(id > best_id)
         {
            best_id = id;
            signal_index = candidates[i];
         }
      }
   }

   for(int c = 0; c < ArraySize(candidates); c++)
   {
      int i = candidates[c];
      SOrderBlock block = g_blocks[i];
      string details = "";
      bool is_selected = (i == signal_index);

      if(ApenasBlocoMaisRecente && !is_selected)
      {
         LogBlockSkip(block, SKIP_NOT_NEWEST, "bloco mais antigo ignorado");
         continue;
      }

      if(UmaDirecaoPorVez && HasPendingOppositeDirection(block.is_buy))
      {
         LogBlockSkip(block, SKIP_OPPOSITE_DIRECTION, "");
         continue;
      }

      ENUM_SKIP_REASON reason = EvaluateBlock(block, details);
      if(reason != SKIP_READY)
         continue;

      RegisterObSignal(block);
      return;
   }
}

//+------------------------------------------------------------------+
bool EvaluateBinaryCandleFavor(const bool is_buy,const double middle_ob,
                               const double candle_open,const double candle_close)
{
   if(ObBinariaUsarCorDaVela)
   {
      if(MathAbs(candle_close - candle_open) <= _Point * 0.5)
         return false;

      if(is_buy)
         return (candle_close > candle_open);

      return (candle_close < candle_open);
   }

   if(MathAbs(candle_close - middle_ob) <= _Point * 0.5)
      return false;

   if(is_buy)
      return (candle_close > middle_ob);

   return (candle_close < middle_ob);
}

//+------------------------------------------------------------------+
bool IsBinaryDoji(const bool is_buy,const double middle_ob,
                  const double candle_open,const double candle_close)
{
   if(ObBinariaUsarCorDaVela)
      return (MathAbs(candle_close - candle_open) <= _Point * 0.5);

   return (MathAbs(candle_close - middle_ob) <= _Point * 0.5);
}

//+------------------------------------------------------------------+
void RemovePendingBinary(const int index)
{
   int last = ArraySize(g_pending_binary) - 1;
   if(index < 0 || index > last)
      return;

   if(index != last)
      g_pending_binary[index] = g_pending_binary[last];

   ArrayResize(g_pending_binary, last);
}

//+------------------------------------------------------------------+
void StoreClosedSignal(const SObSignalRecord &rec)
{
   int size = ArraySize(g_closed_signals);
   ArrayResize(g_closed_signals, size + 1);
   g_closed_signals[size] = rec;
}

//+------------------------------------------------------------------+
datetime ServerTimeToGmt(const datetime server_time)
{
   return server_time - (TimeCurrent() - TimeGMT());
}

//+------------------------------------------------------------------+
datetime GmtToBrasilia(const datetime gmt_time)
{
   return gmt_time + FusoHorarioBrasilia * 3600;
}

//+------------------------------------------------------------------+
datetime EntryBarToBrasilia(const datetime entry_bar_time)
{
   return GmtToBrasilia(ServerTimeToGmt(entry_bar_time));
}

//+------------------------------------------------------------------+
int BrasiliaDayKey(const datetime entry_bar_time)
{
   MqlDateTime dt;
   TimeToStruct(EntryBarToBrasilia(entry_bar_time), dt);
   return dt.year * 10000 + dt.mon * 100 + dt.day;
}

//+------------------------------------------------------------------+
string BrasiliaTimeText(const datetime entry_bar_time)
{
   return TimeToString(EntryBarToBrasilia(entry_bar_time), TIME_DATE | TIME_MINUTES);
}

//+------------------------------------------------------------------+
int BrasiliaHourFromBar(const datetime entry_bar_time)
{
   MqlDateTime dt;
   TimeToStruct(EntryBarToBrasilia(entry_bar_time), dt);
   return dt.hour;
}

//+------------------------------------------------------------------+
bool IsWithinGerenciamentoWindow(const datetime entry_bar_time)
{
   MqlDateTime dt;
   TimeToStruct(EntryBarToBrasilia(entry_bar_time), dt);

   if(HoraInicioBrasilia < HoraFimBrasilia)
      return (dt.hour >= HoraInicioBrasilia && dt.hour < HoraFimBrasilia);

   return (dt.hour >= HoraInicioBrasilia || dt.hour < HoraFimBrasilia);
}

//+------------------------------------------------------------------+
void RecalculatePrimeiraMaoFromBank()
{
   if(BancaInicialOb <= 0.0 || PercentualPrimeiraMaoBanca <= 0.0)
   {
      g_ger_primeira_mao = 0.0;
      return;
   }

   g_ger_primeira_mao = NormalizeDouble(g_ger_banca * PercentualPrimeiraMaoBanca / 100.0, 2);

   if(g_ger_primeira_mao < 0.01)
      g_ger_primeira_mao = 0.01;
}

//+------------------------------------------------------------------+
void StartNewBankCycle()
{
   g_ger_banca = BancaInicialOb;
   g_ger_ops_hoje = 0;
   g_ger_wins_ciclo = 0;
   g_ger_losses_ciclo = 0;
   g_ger_ops_ciclo = 0;
   g_ger_dias_ciclo = 0;
   g_ger_ciclo_inicio_key = 0;
   g_ger_ultimo_dia_key = 0;
   RecalculatePrimeiraMaoFromBank();
   g_ger_proxima_entrada = g_ger_primeira_mao;
}

//+------------------------------------------------------------------+
void OnMetaBancaAtingida()
{
   g_ger_metas_atingidas++;

   if(AtivarLogDiagnostico)
   {
      Print("[Gerenciamento OB] META ATINGIDA! Banca chegou a ",
            DoubleToString(g_ger_banca, 2),
            " | meta=", DoubleToString(MetaBancaOb, 2),
            " | total metas=", g_ger_metas_atingidas);
   }

   StartNewBankCycle();
}

//+------------------------------------------------------------------+
void OnBancaZerada()
{
   g_ger_bancas_zeradas++;

   if(AtivarLogDiagnostico)
   {
      Print("[Gerenciamento OB] BANCA ZERADA! Total zeradas=", g_ger_bancas_zeradas);
   }

   StartNewBankCycle();
}

//+------------------------------------------------------------------+
void CheckBankLimitsAfterTrade()
{
   if(g_ger_banca >= MetaBancaOb)
   {
      OnMetaBancaAtingida();
      return;
   }

   if(g_ger_banca <= 0.0)
      OnBancaZerada();
}

//+------------------------------------------------------------------+
void ResetGerenciamentoOb()
{
   g_ger_metas_atingidas = 0;
   g_ger_bancas_zeradas = 0;
   g_ger_ops_contadas = 0;
   g_ger_sinais_fora_janela = 0;
   ArrayResize(g_ger_processed_ids, 0);
   StartNewBankCycle();
}

//+------------------------------------------------------------------+
void ResetGerenciamentoCycleState(const int day_key)
{
   g_ger_ops_hoje = 0;
   g_ger_wins_ciclo = 0;
   g_ger_losses_ciclo = 0;
   g_ger_ops_ciclo = 0;
   g_ger_dias_ciclo = 1;
   g_ger_ciclo_inicio_key = day_key;
   g_ger_ultimo_dia_key = day_key;
   g_ger_banca = BancaInicialOb;
   RecalculatePrimeiraMaoFromBank();
   g_ger_proxima_entrada = g_ger_primeira_mao;
}

//+------------------------------------------------------------------+
bool IsGerenciamentoProcessed(const ulong signal_id)
{
   for(int i = 0; i < ArraySize(g_ger_processed_ids); i++)
   {
      if(g_ger_processed_ids[i] == signal_id)
         return true;
   }
   return false;
}

//+------------------------------------------------------------------+
void MarkGerenciamentoProcessed(const ulong signal_id)
{
   if(signal_id == 0 || IsGerenciamentoProcessed(signal_id))
      return;

   int size = ArraySize(g_ger_processed_ids);
   ArrayResize(g_ger_processed_ids, size + 1);
   g_ger_processed_ids[size] = signal_id;
}

//+------------------------------------------------------------------+
void EnsureGerenciamentoDay(const datetime entry_bar_time)
{
   int day_key = BrasiliaDayKey(entry_bar_time);

   if(g_ger_ciclo_inicio_key == 0)
   {
      ResetGerenciamentoCycleState(day_key);
      return;
   }

   if(day_key == g_ger_ultimo_dia_key)
      return;

   g_ger_ops_hoje = 0;
   g_ger_dias_ciclo++;
   g_ger_ultimo_dia_key = day_key;

   if(UsarLimiteDiasGerenciamento && g_ger_dias_ciclo > DiasGerenciamentoOb)
   {
      if(AtivarLogDiagnostico)
      {
         Print("[Gerenciamento OB] Limite de ", DiasGerenciamentoOb,
               " dias atingido sem meta. Reiniciando banca em ",
               DoubleToString(BancaInicialOb, 2));
      }

      StartNewBankCycle();
      g_ger_ciclo_inicio_key = day_key;
      g_ger_ultimo_dia_key = day_key;
      g_ger_dias_ciclo = 1;
   }
}

//+------------------------------------------------------------------+
void ProcessGerenciamentoOb(const ulong signal_id,const datetime entry_bar_time,
                            const bool is_win,const string block_key)
{
   g_last_ger_stake = 0.0;
   g_last_ger_profit = 0.0;

   if(!AtivarGerenciamentoOb)
      return;

   if(signal_id == 0 || IsGerenciamentoProcessed(signal_id))
      return;

   if(GerenciamentoSomenteJanela && !IsWithinGerenciamentoWindow(entry_bar_time))
   {
      g_ger_sinais_fora_janela++;

      if(AtivarLogDiagnostico)
      {
         Print("[Gerenciamento OB] Fora da janela | ", block_key,
               " | BRT ", BrasiliaTimeText(entry_bar_time),
               " (hora ", BrasiliaHourFromBar(entry_bar_time),
               " | janela ", HoraInicioBrasilia, "h-", HoraFimBrasilia, "h)");
      }

      return;
   }

   EnsureGerenciamentoDay(entry_bar_time);

   if(UsarLimiteOperacoesPorDia && g_ger_ops_hoje >= OperacoesPorDiaOb)
      return;

   if(g_ger_banca <= 0.0)
      return;

   if(g_ger_primeira_mao <= 0.0)
      RecalculatePrimeiraMaoFromBank();

   if(g_ger_primeira_mao <= 0.0)
      return;

   double stake = g_ger_proxima_entrada;
   if(stake <= 0.0)
      stake = g_ger_primeira_mao;

   if(stake > g_ger_banca)
      stake = g_ger_banca;

   if(stake <= 0.0)
      return;

   double profit = 0.0;

   if(is_win)
   {
      profit = stake * (PayoffObPercent / 100.0);
      g_ger_banca += profit;
      g_ger_wins_ciclo++;
      g_ger_proxima_entrada = profit + g_ger_primeira_mao;
   }
   else
   {
      profit = -stake;
      g_ger_banca -= stake;
      g_ger_losses_ciclo++;
      RecalculatePrimeiraMaoFromBank();
      g_ger_proxima_entrada = g_ger_primeira_mao;
   }

   g_ger_ops_hoje++;
   g_ger_ops_ciclo++;
   g_ger_ops_contadas++;
   g_last_ger_stake = stake;
   g_last_ger_profit = profit;
   MarkGerenciamentoProcessed(signal_id);

   if(AtivarLogDiagnostico)
   {
      Print("[Gerenciamento OB] ", block_key,
            " | ", (is_win ? "VERDE" : "VERMELHA"),
            " | entrada=", DoubleToString(stake, 2),
            " | lucro=", DoubleToString(profit, 2),
            " | banca=", DoubleToString(g_ger_banca, 2),
            " / meta ", DoubleToString(MetaBancaOb, 2),
            " | proxima=", DoubleToString(g_ger_proxima_entrada, 2),
            " | ops hoje ", g_ger_ops_hoje,
            (UsarLimiteOperacoesPorDia ? ("/" + IntegerToString(OperacoesPorDiaOb)) : " (sem limite)"),
            " | dia ", g_ger_dias_ciclo,
            (UsarLimiteDiasGerenciamento ? ("/" + IntegerToString(DiasGerenciamentoOb)) : " (sem limite)"));
   }

   CheckBankLimitsAfterTrade();
}

//+------------------------------------------------------------------+
string ResultMarkerName(const ulong signal_id)
{
   return g_marker_prefix + IntegerToString((long)signal_id);
}

//+------------------------------------------------------------------+
string ResultMarkerLabelName(const ulong signal_id)
{
   return g_marker_label_prefix + IntegerToString((long)signal_id);
}

//+------------------------------------------------------------------+
string EntryLineName(const ulong signal_id)
{
   return g_entry_line_prefix + IntegerToString((long)signal_id);
}

//+------------------------------------------------------------------+
string EntryTagName(const ulong signal_id)
{
   return g_entry_tag_prefix + IntegerToString((long)signal_id);
}

//+------------------------------------------------------------------+
bool IsEaChartObjectName(const string name)
{
   if(StringFind(name, g_marker_prefix) == 0)
      return true;
   if(StringFind(name, g_marker_label_prefix) == 0)
      return true;
   if(StringFind(name, g_entry_line_prefix) == 0)
      return true;
   if(StringFind(name, g_entry_tag_prefix) == 0)
      return true;
   if(StringFind(name, g_marker_vline_prefix) == 0)
      return true;
   if(StringFind(name, g_marker_result_prefix) == 0)
      return true;

   return false;
}

//+------------------------------------------------------------------+
void DeleteEaChartObjects(const bool include_entry_lines)
{
   int total = ObjectsTotal(0, 0, -1);

   for(int i = total - 1; i >= 0; i--)
   {
      string name = ObjectName(0, i, 0, -1);

      if(!IsEaChartObjectName(name))
         continue;

      if(!include_entry_lines &&
         (StringFind(name, g_entry_line_prefix) == 0 || StringFind(name, g_entry_tag_prefix) == 0))
         continue;

      ObjectDelete(0, name);
   }

   g_last_entry_line_name = "";
}

//+------------------------------------------------------------------+
void TrimEntryPriceLines()
{
   if(MaxLinhasEntradaNoGrafico <= 0)
      return;

   ulong ids[];
   ArrayResize(ids, 0);

   int total = ObjectsTotal(0, 0, -1);
   for(int i = 0; i < total; i++)
   {
      string name = ObjectName(0, i, 0, -1);
      if(StringFind(name, g_entry_line_prefix) != 0)
         continue;

      string id_text = StringSubstr(name, StringLen(g_entry_line_prefix));
      ulong id = (ulong)StringToInteger(id_text);
      int size = ArraySize(ids);
      ArrayResize(ids, size + 1);
      ids[size] = id;
   }

   int count = ArraySize(ids);
   if(count <= MaxLinhasEntradaNoGrafico)
      return;

   ArraySort(ids);

   int remove_count = count - MaxLinhasEntradaNoGrafico;
   for(int i = 0; i < remove_count; i++)
   {
      ObjectDelete(0, EntryLineName(ids[i]));
      ObjectDelete(0, EntryTagName(ids[i]));
   }
}

//+------------------------------------------------------------------+
void DrawEntryPriceLine(const ulong signal_id,const SOrderBlock &block,
                        const datetime entry_bar_time)
{
   if(!DesenharLinhaPrecoEntrada)
      return;

   string line_name = EntryLineName(signal_id);
   string tag_name  = EntryTagName(signal_id);
   double price = NormalizePrice(block.middle);
   string direcao = block.is_buy ? "COMPRA" : "VENDA";
   color line_color = block.is_buy ? clrDodgerBlue : clrOrangeRed;
   int width = MathMax(LinhaEntradaEspessura, 1);

   if(g_last_entry_line_name != "" && ObjectFind(0, g_last_entry_line_name) >= 0)
      ObjectSetInteger(0, g_last_entry_line_name, OBJPROP_WIDTH, width);

   if(ObjectFind(0, line_name) >= 0)
      ObjectDelete(0, line_name);

   if(ObjectFind(0, tag_name) >= 0)
      ObjectDelete(0, tag_name);

   if(!ObjectCreate(0, line_name, OBJ_HLINE, 0, 0, price))
   {
      if(AtivarLogDiagnostico)
         Print("AVISO: falha ao criar linha de entrada ", line_name, " erro=", GetLastError());
      return;
   }

   ObjectSetInteger(0, line_name, OBJPROP_COLOR, line_color);
   ObjectSetInteger(0, line_name, OBJPROP_STYLE, STYLE_SOLID);
   ObjectSetInteger(0, line_name, OBJPROP_WIDTH, width + 1);
   ObjectSetInteger(0, line_name, OBJPROP_SELECTABLE, false);
   ObjectSetInteger(0, line_name, OBJPROP_HIDDEN, false);
   ObjectSetInteger(0, line_name, OBJPROP_BACK, false);
   ObjectSetString(0, line_name, OBJPROP_TEXT,
                   "OB " + direcao + " @ " + DoubleToString(price, _Digits));
   ObjectSetString(0, line_name, OBJPROP_TOOLTIP,
                   "Clique na corretora OB: " + direcao + " @ " + DoubleToString(price, _Digits));

   datetime tag_time = entry_bar_time + (datetime)PeriodSeconds(_Period) * 3;
   if(ObjectCreate(0, tag_name, OBJ_TEXT, 0, tag_time, price))
   {
      ObjectSetString(0, tag_name, OBJPROP_TEXT,
                      direcao + " @ " + DoubleToString(price, _Digits));
      ObjectSetInteger(0, tag_name, OBJPROP_COLOR, line_color);
      ObjectSetInteger(0, tag_name, OBJPROP_FONTSIZE, 9);
      ObjectSetString(0, tag_name, OBJPROP_FONT, "Arial Bold");
      ObjectSetInteger(0, tag_name, OBJPROP_ANCHOR, ANCHOR_LEFT_LOWER);
      ObjectSetInteger(0, tag_name, OBJPROP_SELECTABLE, false);
      ObjectSetInteger(0, tag_name, OBJPROP_HIDDEN, false);
      ObjectSetInteger(0, tag_name, OBJPROP_BACK, false);
   }

   g_last_entry_line_name = line_name;
   TrimEntryPriceLines();
   ChartRedraw(0);
}

//+------------------------------------------------------------------+
string ResultVLineName(const ulong signal_id)
{
   return g_marker_vline_prefix + IntegerToString((long)signal_id);
}

//+------------------------------------------------------------------+
string ResultTextName(const ulong signal_id)
{
   return g_marker_result_prefix + IntegerToString((long)signal_id);
}

//+------------------------------------------------------------------+
long EAChartId()
{
   if(g_chart_id > 0)
      return g_chart_id;

   return ChartID();
}

//+------------------------------------------------------------------+
bool ResultMarkerExists(const ulong signal_id)
{
   long chart = EAChartId();
   return ObjectFind(chart, ResultMarkerName(signal_id)) >= 0;
}

//+------------------------------------------------------------------+
void DrawResultMarker(const ulong signal_id,const datetime entry_bar_time,
                      const int bar_shift,const bool is_buy,const bool is_win,
                      const bool force_redraw=false)
{
   if(!MarcarResultadoNoGrafico || bar_shift < 0)
      return;

   long chart = EAChartId();
   string name = ResultMarkerName(signal_id);
   string label_name = ResultMarkerLabelName(signal_id);
   string result_name = ResultTextName(signal_id);
   string vline_name = ResultVLineName(signal_id);

   if(!force_redraw && ObjectFind(chart, name) >= 0)
      return;

   ObjectDelete(chart, name);
   ObjectDelete(chart, label_name);
   ObjectDelete(chart, result_name);
   ObjectDelete(chart, vline_name);

   double bar_high = iHigh(_Symbol, _Period, bar_shift);
   double bar_low  = iLow(_Symbol, _Period, bar_shift);
   double offset = MathMax(MarkadorOffsetPontos, 10) * _Point;
   double arrow_price = is_win ? (bar_high + offset) : (bar_low - offset);
   double label_price = bar_high + offset * 1.2;
   double body_mid = (bar_high + bar_low) * 0.5;
   string direcao = is_buy ? "COMPRA" : "VENDA";
   string dir_tag = is_buy ? "C" : "V";
   string result_tag = is_win ? "WIN" : "LOSS";

   if(ObjectCreate(chart, vline_name, OBJ_VLINE, 0, entry_bar_time, 0))
   {
      ObjectSetInteger(chart, vline_name, OBJPROP_COLOR, is_win ? clrLime : clrRed);
      ObjectSetInteger(chart, vline_name, OBJPROP_STYLE, STYLE_DOT);
      ObjectSetInteger(chart, vline_name, OBJPROP_WIDTH, 1);
      ObjectSetInteger(chart, vline_name, OBJPROP_SELECTABLE, false);
      ObjectSetInteger(chart, vline_name, OBJPROP_BACK, false);
      ObjectSetInteger(chart, vline_name, OBJPROP_ZORDER, 1000);
   }

   if(!ObjectCreate(chart, name, OBJ_ARROW, 0, entry_bar_time, arrow_price))
   {
      if(AtivarLogDiagnostico)
         Print("AVISO: falha ao criar marcador ", name, " shift=", bar_shift, " erro=", GetLastError());
      return;
   }

   ObjectSetInteger(chart, name, OBJPROP_ARROWCODE, is_win ? 233 : 234);
   ObjectSetInteger(chart, name, OBJPROP_COLOR, is_win ? clrLime : clrRed);
   ObjectSetInteger(chart, name, OBJPROP_WIDTH, 3);
   ObjectSetInteger(chart, name, OBJPROP_ANCHOR, is_win ? ANCHOR_BOTTOM : ANCHOR_TOP);
   ObjectSetInteger(chart, name, OBJPROP_SELECTABLE, false);
   ObjectSetInteger(chart, name, OBJPROP_HIDDEN, false);
   ObjectSetInteger(chart, name, OBJPROP_BACK, false);
   ObjectSetInteger(chart, name, OBJPROP_ZORDER, 1001);
   ObjectSetString(chart, name, OBJPROP_TOOLTIP,
                   direcao + " | " + result_tag + " #" + IntegerToString((long)signal_id));

   if(ObjectCreate(chart, result_name, OBJ_TEXT, 0, entry_bar_time, body_mid))
   {
      ObjectSetString(chart, result_name, OBJPROP_TEXT, result_tag + " " + dir_tag);
      ObjectSetInteger(chart, result_name, OBJPROP_COLOR, is_win ? clrLime : clrRed);
      ObjectSetInteger(chart, result_name, OBJPROP_FONTSIZE, 11);
      ObjectSetString(chart, result_name, OBJPROP_FONT, "Arial Bold");
      ObjectSetInteger(chart, result_name, OBJPROP_ANCHOR, ANCHOR_CENTER);
      ObjectSetInteger(chart, result_name, OBJPROP_SELECTABLE, false);
      ObjectSetInteger(chart, result_name, OBJPROP_HIDDEN, false);
      ObjectSetInteger(chart, result_name, OBJPROP_BACK, false);
      ObjectSetInteger(chart, result_name, OBJPROP_ZORDER, 1002);
   }

   if(ObjectCreate(chart, label_name, OBJ_TEXT, 0, entry_bar_time, label_price))
   {
      ObjectSetString(chart, label_name, OBJPROP_TEXT, dir_tag);
      ObjectSetInteger(chart, label_name, OBJPROP_COLOR, is_buy ? clrDodgerBlue : clrOrangeRed);
      ObjectSetInteger(chart, label_name, OBJPROP_FONTSIZE, 10);
      ObjectSetString(chart, label_name, OBJPROP_FONT, "Arial Bold");
      ObjectSetInteger(chart, label_name, OBJPROP_ANCHOR, ANCHOR_LOWER);
      ObjectSetInteger(chart, label_name, OBJPROP_SELECTABLE, false);
      ObjectSetInteger(chart, label_name, OBJPROP_HIDDEN, false);
      ObjectSetInteger(chart, label_name, OBJPROP_BACK, false);
      ObjectSetInteger(chart, label_name, OBJPROP_ZORDER, 1002);
   }

   if(AtivarLogDiagnostico)
   {
      Print("Marcador ", result_tag, " desenhado | id=", signal_id,
            " | ", direcao, " | vela ", TimeToString(entry_bar_time, TIME_DATE | TIME_MINUTES),
            " | shift=", bar_shift);
   }
}

//+------------------------------------------------------------------+
void DrawResultMarkerFromRecord(const SObSignalRecord &rec,const bool force_redraw=false)
{
   if(rec.resultado != "VERDE" && rec.resultado != "VERMELHA")
      return;

   int shift = iBarShift(_Symbol, _Period, rec.entry_bar_time, true);
   if(shift < 0)
      return;

   bool is_buy = (rec.tipo == "COMPRA");
   bool is_win = (rec.resultado == "VERDE");
   DrawResultMarker(rec.signal_id, rec.entry_bar_time, shift, is_buy, is_win, force_redraw);
}

//+------------------------------------------------------------------+
void EnsureResultMarkersVisible()
{
   if(!MarcarResultadoNoGrafico)
      return;

   bool any_new = false;

   for(int i = 0; i < ArraySize(g_closed_signals); i++)
   {
      SObSignalRecord rec = g_closed_signals[i];
      if(rec.resultado != "VERDE" && rec.resultado != "VERMELHA")
         continue;

      if(ResultMarkerExists(rec.signal_id))
         continue;

      DrawResultMarkerFromRecord(rec);
      any_new = true;
   }

   if(any_new)
      ChartRedraw(EAChartId());
}

//+------------------------------------------------------------------+
void RedrawAllResultMarkers()
{
   if(!MarcarResultadoNoGrafico)
      return;

   for(int i = 0; i < ArraySize(g_closed_signals); i++)
      DrawResultMarkerFromRecord(g_closed_signals[i], true);

   ChartRedraw(EAChartId());
}

//+------------------------------------------------------------------+
void ProcessBinaryCandleChecks()
{
   if(ArraySize(g_pending_binary) == 0)
      return;

   datetime current_bar_time = iTime(_Symbol, _Period, 0);

   for(int i = ArraySize(g_pending_binary) - 1; i >= 0; i--)
   {
      SPendingBinaryCheck pending = g_pending_binary[i];

      if(current_bar_time <= pending.entry_bar_time)
         continue;

      int shift = iBarShift(_Symbol, _Period, pending.entry_bar_time, true);
      if(shift < 0)
      {
         RemovePendingBinary(i);
         continue;
      }

      double candle_open  = iOpen(_Symbol, _Period, shift);
      double candle_close = iClose(_Symbol, _Period, shift);
      double diff_pts = 0.0;

      if(pending.is_buy)
         diff_pts = (candle_close - pending.middle_ob) / _Point;
      else
         diff_pts = (pending.middle_ob - candle_close) / _Point;

      string resultado = "";

      if(IsBinaryDoji(pending.is_buy, pending.middle_ob, candle_open, candle_close))
      {
         resultado = "DOJI";
         g_ob_doji++;
      }
      else if(EvaluateBinaryCandleFavor(pending.is_buy, pending.middle_ob, candle_open, candle_close))
      {
         resultado = "VERDE";
         g_ob_verde++;
      }
      else
      {
         resultado = "VERMELHA";
         g_ob_vermelha++;
      }

      if(resultado == "VERDE" || resultado == "VERMELHA")
      {
         DrawResultMarker(pending.signal_id, pending.entry_bar_time, shift,
                          pending.is_buy, resultado == "VERDE");
         ProcessGerenciamentoOb(pending.signal_id, pending.entry_bar_time,
                                resultado == "VERDE", pending.block_key);
         SendObVirtualResultToPanel(
            pending,
            resultado,
            candle_close,
            g_last_ger_stake,
            g_last_ger_profit
         );
      }
      else if(resultado == "DOJI")
      {
         SendObVirtualResultToPanel(
            pending,
            resultado,
            candle_close,
            0.0,
            0.0
         );
      }

      SObSignalRecord rec;
      rec.signal_id = pending.signal_id;
      rec.block_key = pending.block_key;
      rec.tipo = pending.is_buy ? "COMPRA" : "VENDA";
      rec.entry_bar_time = pending.entry_bar_time;
      rec.resolve_time = TimeCurrent();
      rec.middle_ob = pending.middle_ob;
      rec.candle_open = candle_open;
      rec.candle_close = candle_close;
      rec.resultado = resultado;
      rec.diff_pts = diff_pts;
      rec.ger_stake = g_last_ger_stake;
      rec.ger_profit = g_last_ger_profit;
      rec.ger_banca_depois = g_ger_banca;
      StoreClosedSignal(rec);

      if(resultado == "VERDE" || resultado == "VERMELHA")
         ChartRedraw(EAChartId());

      if(AtivarLogDiagnostico)
      {
         Print("OB Binaria: ", pending.block_key,
               " | ", rec.tipo,
               " | vela ", TimeToString(pending.entry_bar_time, TIME_DATE | TIME_MINUTES),
               " | BRT ", BrasiliaTimeText(pending.entry_bar_time),
               " | meio OB=", DoubleToString(pending.middle_ob, _Digits),
               " | fechou ", resultado,
               " | open=", DoubleToString(candle_open, _Digits),
               " | close=", DoubleToString(candle_close, _Digits),
               " | diff vs meio=", DoubleToString(diff_pts, 0), " pts");
      }

      RemovePendingBinary(i);
   }
}

//+------------------------------------------------------------------+
string PlacarObBinariaText()
{
   int total = g_ob_verde + g_ob_vermelha + g_ob_doji;
   double acerto = 0.0;

   if((g_ob_verde + g_ob_vermelha) > 0)
      acerto = 100.0 * g_ob_verde / (g_ob_verde + g_ob_vermelha);

   string texto = "Placar OB: VERDE " + IntegerToString(g_ob_verde) +
                  " | VERMELHA " + IntegerToString(g_ob_vermelha);

   if(g_ob_doji > 0)
      texto += " | DOJI " + IntegerToString(g_ob_doji);

   texto += " | Total " + IntegerToString(total);

   if(g_ob_verde + g_ob_vermelha > 0)
      texto += " | Acerto " + DoubleToString(acerto, 1) + "%";

   return texto;
}

//+------------------------------------------------------------------+
string PlacarHistoricoText()
{
   if(!AtivarBacktestHistorico)
      return "Backtest historico: DESATIVADO";

   if(!g_hist_backtest_done)
      return "Backtest historico: aguardando OB no grafico...";

   double acerto = 0.0;
   if(g_hist_verde + g_hist_vermelha > 0)
      acerto = 100.0 * g_hist_verde / (g_hist_verde + g_hist_vermelha);

   string texto = "Backtest " + IntegerToString(g_hist_velas_analisadas) + " velas: " +
                  "TAKE " + IntegerToString(g_hist_verde) +
                  " | LOSS " + IntegerToString(g_hist_vermelha);

   if(g_hist_doji > 0)
      texto += " | DOJI " + IntegerToString(g_hist_doji);

   texto += " | Total " + IntegerToString(g_hist_total_sinais);

   if(g_hist_verde + g_hist_vermelha > 0)
      texto += " | Acerto " + DoubleToString(acerto, 1) + "%";

   return texto;
}

//+------------------------------------------------------------------+
string PlacarGerenciamentoObText()
{
   if(!AtivarGerenciamentoOb)
      return "Gerenciamento OB: DESATIVADO";

   double pct_meta = 0.0;
   if(MetaBancaOb > 0.0)
      pct_meta = 100.0 * g_ger_banca / MetaBancaOb;

   double lucro_ciclo = g_ger_banca - BancaInicialOb;

   string texto = "Banca: " + DoubleToString(g_ger_banca, 2) +
                  " / Meta: " + DoubleToString(MetaBancaOb, 2) +
                  " (" + DoubleToString(pct_meta, 1) + "% da meta)";

   texto += "\nLucro ciclo: " + DoubleToString(lucro_ciclo, 2) +
            " | Ops banca: " + IntegerToString(g_ger_ops_contadas) +
            " | Fora janela: " + IntegerToString(g_ger_sinais_fora_janela);

   texto += "\nInicial: " + DoubleToString(BancaInicialOb, 2) +
            " | payout " + DoubleToString(PayoffObPercent, 0) + "%";

   texto += "\n1a mao: " + DoubleToString(g_ger_primeira_mao, 2) +
            " (" + DoubleToString(PercentualPrimeiraMaoBanca, 1) + "% banca)" +
            " | proxima: " + DoubleToString(g_ger_proxima_entrada, 2);

   texto += "\nCiclo W " + IntegerToString(g_ger_wins_ciclo) +
            " L " + IntegerToString(g_ger_losses_ciclo) +
            " | Metas: " + IntegerToString(g_ger_metas_atingidas) +
            " | Zeradas: " + IntegerToString(g_ger_bancas_zeradas);

   texto += "\nHoje " + IntegerToString(g_ger_ops_hoje);

   if(UsarLimiteOperacoesPorDia)
      texto += "/" + IntegerToString(OperacoesPorDiaOb) + " ops na banca (limite diario ON)";
   else
      texto += " ops na banca (limite diario OFF)";

   if(UsarLimiteDiasGerenciamento)
      texto += " | dia " + IntegerToString(g_ger_dias_ciclo) + "/" + IntegerToString(DiasGerenciamentoOb);
   else
      texto += " | dias: sem limite";

   if(GerenciamentoSomenteJanela)
      texto += "\nHorario banca: " + IntegerToString(HoraInicioBrasilia) + "h-" +
               IntegerToString(HoraFimBrasilia) + "h BRT";
   else
      texto += "\nHorario banca: todos os sinais OB contam";

   return texto;
}

//+------------------------------------------------------------------+
string BuildCsvFilename()
{
   return PrefixoArquivoCsv + "_" + _Symbol + "_" + EnumToString(_Period) + ".csv";
}

//+------------------------------------------------------------------+
string CommonFilesFolder()
{
   return TerminalInfoString(TERMINAL_COMMONDATA_PATH) + "\\Files\\";
}

//+------------------------------------------------------------------+
void ExportClosedSignalsCsv()
{
   if(g_csv_exported)
      return;

   g_csv_exported = true;

   if(!ExportarCsvAutomatico)
      return;

   string filename = BuildCsvFilename();
   int handle = FileOpen(filename, FILE_WRITE | FILE_CSV | FILE_ANSI | FILE_COMMON, ';');
   if(handle == INVALID_HANDLE)
   {
      Print("ERRO: nao foi possivel criar CSV. Erro=", GetLastError());
      return;
   }

   FileWrite(handle,
             "signal_id",
             "bloco",
             "tipo",
             "vela_entrada",
             "resolucao",
             "meio_ob",
             "candle_open",
             "candle_close",
             "resultado",
             "diff_vs_meio_pts",
             "ger_stake",
             "ger_profit",
             "ger_banca_depois");

   int total = ArraySize(g_closed_signals);

   for(int i = 0; i < total; i++)
   {
      SObSignalRecord rec = g_closed_signals[i];

      FileWrite(handle,
                IntegerToString((long)rec.signal_id),
                rec.block_key,
                rec.tipo,
                TimeToString(rec.entry_bar_time, TIME_DATE | TIME_SECONDS),
                TimeToString(rec.resolve_time, TIME_DATE | TIME_SECONDS),
                DoubleToString(rec.middle_ob, _Digits),
                DoubleToString(rec.candle_open, _Digits),
                DoubleToString(rec.candle_close, _Digits),
                rec.resultado,
                DoubleToString(rec.diff_pts, 0),
                DoubleToString(rec.ger_stake, 2),
                DoubleToString(rec.ger_profit, 2),
                DoubleToString(rec.ger_banca_depois, 2));
   }

   FileWrite(handle, "");
   FileWrite(handle, "# RESUMO");
   FileWrite(handle, "# simbolo", _Symbol);
   FileWrite(handle, "# timeframe", EnumToString(_Period));
   FileWrite(handle, "# total_sinais", IntegerToString(total));
   FileWrite(handle, "# ob_verde", IntegerToString(g_ob_verde));
   FileWrite(handle, "# ob_vermelha", IntegerToString(g_ob_vermelha));
   FileWrite(handle, "# ob_doji", IntegerToString(g_ob_doji));

   if(AtivarGerenciamentoOb)
   {
      FileWrite(handle, "# banca_atual", DoubleToString(g_ger_banca, 2));
      FileWrite(handle, "# banca_inicial", DoubleToString(BancaInicialOb, 2));
      FileWrite(handle, "# meta_banca", DoubleToString(MetaBancaOb, 2));
      FileWrite(handle, "# metas_atingidas", IntegerToString(g_ger_metas_atingidas));
      FileWrite(handle, "# bancas_zeradas", IntegerToString(g_ger_bancas_zeradas));
      FileWrite(handle, "# gerenciamento_ob_proxima_entrada", DoubleToString(g_ger_proxima_entrada, 2));
      FileWrite(handle, "# gerenciamento_ob_ops_contadas", IntegerToString(g_ger_ops_contadas));
      FileWrite(handle, "# gerenciamento_ob_fora_janela", IntegerToString(g_ger_sinais_fora_janela));
      FileWrite(handle, "# gerenciamento_ob_losses_ciclo", IntegerToString(g_ger_losses_ciclo));
      FileWrite(handle, "# gerenciamento_ob_wins_ciclo", IntegerToString(g_ger_wins_ciclo));
   }

   FileClose(handle);

   Print("CSV exportado: ", CommonFilesFolder(), filename,
         " | sinais=", total,
         " | VERDE=", g_ob_verde,
         " | VERMELHA=", g_ob_vermelha);
}

//+------------------------------------------------------------------+
void ExportCsvIfNeeded()
{
   if(!IsTesterRun() || !ExportarCsvAutomatico)
      return;

   ExportClosedSignalsCsv();
}

//+------------------------------------------------------------------+
void UpdatePanel()
{
   int monitored = ArraySize(g_blocks);
   int signaled = 0;
   int pending = ArraySize(g_pending_binary);

   for(int i = 0; i < monitored; i++)
   {
      if(g_blocks[i].traded || IsKeyTraded(g_blocks[i].key))
         signaled++;
   }

   Comment("EA ORDERBLOCK PARA OB v1.10\n",
           "Modo: SOMENTE MONITORAMENTO (sem ordens Forex)\n",
           "Painel: ", (InpEnviarSinalPainel ? "sinal ON" : "sinal OFF"),
           " | resultado virtual: ", (InpEnviarResultadoVirtual ? "ON" : "OFF"),
           " | fonte=", TrimPanelText(InpSignalFonte), "\n",
           "Alertas: ", (AtivarAlertasOb ? "ON (popup/som/push no toque OB)" : "OFF"), "\n",
           "Linha entrada: ", (DesenharLinhaPrecoEntrada ? "ON (preco exato p/ corretora OB)" : "OFF"), "\n",
           "Marcadores: ", (MarcarResultadoNoGrafico ? "seta win/loss | C=Compra V=Venda | H=historico" : "OFF"), "\n",
           "Simbolo: ", _Symbol, " | TF: ", EnumToString(_Period), "\n",
           PlacarObBinariaText(), " (ao vivo)\n",
           PlacarHistoricoText(), "\n",
           PlacarGerenciamentoObText(), "\n",
           "Sinais registrados: ", ArraySize(g_closed_signals),
           " | Pendentes: ", pending, "\n",
           "Blocos monitorados: ", monitored, " | Ja sinalizados: ", signaled, "\n",
           "Referencia OB: fechamento vs meio da caixa\n",
           "CSV auto: ", (ExportarCsvAutomatico ? "SIM" : "NAO"),
           " | Pasta: ", CommonFilesFolder(), "\n",
           "Indicador deve estar no mesmo grafico.");
}

//+------------------------------------------------------------------+
