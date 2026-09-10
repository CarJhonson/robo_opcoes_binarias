#property copyright "OpenAI"
#property version   "1.10"
#property description "Order Block Mid Retest + gestao Soros/Gale TP/SL"

#include <Trade\Trade.mqh>

enum ENUM_OB_SG_MODE
{
   OB_SG_WITH_LEVELS = 0,     // Gale com niveis + mao1/mao2
   OB_SG_SOROS_ONLY = 1,      // Somente Soros mao1/mao2 sem niveis
   OB_SG_FULL_RECOVERY = 2    // Recuperar prejuizo acumulado em 1 operacao
};

input bool   RoboLigado = true;
input double Lote = 0.01;
input int    GainPontos = 800;
input int    LossPontos = 400;
input long   MagicNumber = 456789;
input bool   CarregarIndicadorAutomaticamente = true;
input string CaminhoIndicador = "Market\\Supply and Demand Order Blocks MT5";
input string FiltroNomeObjeto = "";
input bool   PermitirApenasUmaPosicao = true;
input bool   UmaEntradaPorDia = true;
input int    HoraInicioOperacao = 9;
input bool   ExigirPrecoSaiaDaZonaAntes = true;
input bool   UsarOrdemLimitNoMid = true;
input int    ToleranciaToqueMidPontos = 20;
input bool   ConfirmarRetornoNoProximoCandle = true;
input int    ToleranciaMudancaZonaPontos = 30;
input bool   AjustarLotePorMargem = false;
input bool   MarcarZonaSemMargemComoOperada = true;
input bool   LogDetalhado = true;
input bool   LogObjetosIndicador = true;
input int    MaxObjetosParaLog = 20;

input group "Gestao Soros/Gale TP/SL"
input bool   InpEnableOpsSorosGale = false; // Ativar gestao Soros/Gale no lote
input ENUM_OB_SG_MODE InpOpsSgMode = OB_SG_WITH_LEVELS; // Modo da gestao
// FULL_RECOVERY: sem mao1/mao2; loss soma prejuizo; proxima operacao tenta recuperar tudo no TP.
input int    InpOpsSorosGaleLevels = 3; // Niveis maximos de gale
input bool   InpOpsSingleHandRecovery = false; // true = recuperar cada nivel em uma mao

CTrade trade;
int indicadorHandle = INVALID_HANDLE;
bool diagnosticoInicialEmitido = false;
bool ultimaFalhaSemMargem = false;
datetime ultimaEntradaExecutada = 0;
datetime ultimoDiaHistoricoExecucao = 0;
bool historicoTemExecucaoHoje = false;

int      g_opsMgmtLevel = 1;
int      g_opsMgmtHand = 1;
bool     g_opsMgmtCycleHadLoss = false;
double   g_opsMgmtLossSumMoney = 0.0;
double   g_opsMgmtNextRiskMoney = 0.0;
double   g_opsMgmtNextLots = 0.0;
int      g_opsMgmtHighestLevel = 0;
double   g_opsMgmtHighestLots = 0.0;
bool     g_opsMgmtPendingEntry = false;
double   g_opsMgmtPendingStakeMoney = 0.0;
double   g_opsMgmtPendingProfitMoney = 0.0;
double   g_opsMgmtPendingLots = 0.0;
int      g_opsMgmtPendingLevel = 1;
int      g_opsMgmtPendingHand = 1;
int      g_opsMgmtLevelCounts[];
ulong    g_opsTpPositionIds[];
ulong    g_opsMgmtPositionIds[];
double   g_opsMgmtPositionStakeMoney[];
double   g_opsMgmtPositionProfitMoney[];
double   g_opsMgmtPositionLots[];
int      g_opsMgmtPositionLevels[];
int      g_opsMgmtPositionHands[];
int      g_opsScoreWins = 0;
int      g_opsScoreLosses = 0;
int      g_opsScoreDraws = 0;

// #region debug-point helper
string DebugEscape(string value) {
   StringReplace(value, "\\", "\\\\");
   StringReplace(value, "\"", "\\\"");
   StringReplace(value, "\r", " ");
   StringReplace(value, "\n", " ");
   return value;
}

void DebugReport(const string hypothesisId, const string location, const string msg, const string dataJson = "{}") {
   string body = StringFormat(
      "{\"sessionId\":\"orderblock-cancel-loop\",\"runId\":\"pre-fix\",\"hypothesisId\":\"%s\",\"location\":\"%s\",\"msg\":\"[DEBUG] %s\",\"data\":%s,\"ts\":%I64d}",
      DebugEscape(hypothesisId),
      DebugEscape(location),
      DebugEscape(msg),
      dataJson,
      (long)TimeCurrent() * 1000
   );
   char payload[];
   char response[];
   string responseHeaders = "";
   StringToCharArray(body, payload, 0, WHOLE_ARRAY, CP_UTF8);
   ArrayResize(payload, MathMax(ArraySize(payload) - 1, 0));
   ResetLastError();
   WebRequest("POST", "http://127.0.0.1:7777/event", "Content-Type: application/json\r\n", 1500, payload, response, responseHeaders);
}
// #endregion

struct SOrderBlockZona {
   string   nome;
   datetime criadoEm;
   datetime expiraEm;
   datetime vistoPorUltimo;
   double   low;
   double   high;
   double   mid;
   int      direcao;   // 1 = compra (demand), -1 = venda (supply), 0 = indefinida
   bool     afastamentoOk;
   bool     armado;
   bool     operado;
   bool     aguardandoConfirmacao;
   datetime barraToque;
   double   lowNoToque;
   double   midNoToque;
   double   highNoToque;
   int      direcaoNoToque;
};

struct SLinhaOBTemp {
   string   chave;
   datetime criadoEm;
   datetime expiraEm;
   datetime vistoPorUltimo;
   double   extreme;
   double   middle;
   double   supres;
   bool     hasExtreme;
   bool     hasMiddle;
   bool     hasSupRes;
};

struct SZonaCanceladaDia {
   string   nome;
   datetime canceladaEm;
};

SOrderBlockZona zonas[];
SZonaCanceladaDia zonasCanceladasDia[];

double DistanciaPontos(const int pontos);
double NormalizarPreco(const double preco);
double NormalizarVolume(const double volume);
double CalcularLoteAjustadoPorMargem(const ENUM_ORDER_TYPE tipo, const double precoEntrada, const double volumeDesejado);
bool NomePassaFiltro(const string nome);
string TrimTexto(string texto);
bool LerRetangulo(const string nome, double &low, double &high, datetime &criadoEm, datetime &expiraEm);
bool LerLinhaOrderBlock(const string nome, string &chave, int &tipoLinha, double &preco, datetime &criadoEm, datetime &expiraEm);
int  EncontrarZona(const string nome);
void RemoverZona(const int idx);
void AtualizarZonas();
void ProcessarEntradas();
bool ExistePosicaoOuOrdemEA();
bool EnviarOrdemZona(const SOrderBlockZona &zona);
void LogObjetosDoGrafico();
bool DentroHorarioOperacao();
bool JaEntrouHoje();
datetime InicioDoDia(const datetime momento);
bool MesmaData(const datetime momentoA, const datetime momentoB);
bool HistoricoTemExecucaoHoje();
string ExtrairNomeZonaDoComentario(const string comentario);
bool ZonaCanceladaHoje(const string nome);
void RegistrarZonaCanceladaHoje(const string nome);
bool ZonaAindaValidaNoTempo(const SOrderBlockZona &zona);
bool OrdemCompativelComZona(const ENUM_ORDER_TYPE tipoOrdem, const double precoOrdem, const SOrderBlockZona &zona, const double toleranciaPreco);
int EncontrarZonaPorComentarioOuFaixa(const string comentario, const ENUM_ORDER_TYPE tipoOrdem, const double precoOrdem, const double toleranciaPreco);
int EncontrarMelhorZonaLimit(const int idxZonaAtual, const MqlTick &tick, const double toleranciaPreco);
void SincronizarOrdensPendentes();
bool ExisteOrdemPendenteParaZona(const SOrderBlockZona &zona);
void MarcarZonaComoOperadaPorComentario(const string comentario);
bool OpsMgmtEnabled();
bool OpsMgmtCycleAtivo();
int OpsMgmtMaxLevels();
void ResetOpsMgmtCycle();
void EnsureOpsMgmtLevelCountsSize();
void RegisterOpsMgmtLevelCount(int displayLevel);
void UpdateOpsMgmtExtremes(int displayLevel, double lots);
double OpsNextRecoveryRiskMoney(double totalFailedRisk);
void UpdateOpsMgmtNextLotPreview(double referenceLots, double referenceStakeMoney);
void AdvanceOpsMgmtFromClosedTrade(string resultValue, double stakeMoney, double profitMoney, double closedLots);
string SgModeText(ENUM_OB_SG_MODE mode);
string OpsMgmtStatusText();
string ToLowerText(string value);
double EstimarDinheiroMovimentoPorLote(const ENUM_ORDER_TYPE tipo, const double entrada, const double saida);
bool ResolveOpsLots(const ENUM_ORDER_TYPE tipo, const double entrada, double &volume, double &expectedTpMoney, double &expectedSlMoney);
void SetOpsMgmtPendingEntry(double stakeMoney, double profitMoney, double lots, int level, int hand);
void RegisterOpsMgmtTrackedPosition(ulong positionId);
bool ConsumeOpsMgmtTrackedPosition(ulong positionId, double &stakeMoney, double &profitMoney, double &lots, int &level, int &hand);
void TrackOpsTpPosition(ulong positionId);
bool ConsumeTrackedOpsTpPosition(ulong positionId);
void AtualizarComentarioSg();

int OnInit() {
   trade.SetExpertMagicNumber(MagicNumber);
   trade.SetDeviationInPoints(20);
   ArrayResize(zonas, 0);
   ResetOpsMgmtCycle();
   ArrayResize(g_opsMgmtLevelCounts, 0);
   ArrayResize(g_opsTpPositionIds, 0);
   ArrayResize(g_opsMgmtPositionIds, 0);
   ArrayResize(g_opsMgmtPositionStakeMoney, 0);
   ArrayResize(g_opsMgmtPositionProfitMoney, 0);
   ArrayResize(g_opsMgmtPositionLots, 0);
   ArrayResize(g_opsMgmtPositionLevels, 0);
   ArrayResize(g_opsMgmtPositionHands, 0);
   g_opsScoreWins = 0;
   g_opsScoreLosses = 0;
   g_opsScoreDraws = 0;

   if(CarregarIndicadorAutomaticamente) {
      indicadorHandle = iCustom(_Symbol, PERIOD_CURRENT, CaminhoIndicador);
      if(indicadorHandle == INVALID_HANDLE) {
         Print("OB EA: falha ao carregar indicador via iCustom: ", CaminhoIndicador, " | erro=", GetLastError());
      } else {
         if(!ChartIndicatorAdd(0, 0, indicadorHandle)) {
            Print("OB EA: indicador carregado, mas nao foi possivel adicionar no grafico. erro=", GetLastError());
         } else {
            Print("OB EA: indicador adicionado ao grafico: ", CaminhoIndicador);
         }
      }
   }

   // #region debug-point A:init
   DebugReport("A", "ea_orderblock_retorno.mq5:OnInit", "init", StringFormat("{\"indicatorHandle\":%d,\"autoLoad\":%s,\"indicator\":\"%s\",\"horaInicio\":%d,\"usarLimitMid\":%s}", indicadorHandle, (CarregarIndicadorAutomaticamente ? "true" : "false"), DebugEscape(CaminhoIndicador), HoraInicioOperacao, (UsarOrdemLimitNoMid ? "true" : "false")));
   // #endregion

   if(LogObjetosIndicador) {
      LogObjetosDoGrafico();
   }

   if(InpEnableOpsSorosGale) {
      PrintFormat("OB EA: Soros/Gale TP/SL ON | modo=%s | niveis=%d | 1mao=%s",
                  SgModeText(InpOpsSgMode),
                  OpsMgmtMaxLevels(),
                  (InpOpsSingleHandRecovery ? "true" : "false"));
   }
   AtualizarComentarioSg();
   return(INIT_SUCCEEDED);
}

void OnDeinit(const int reason) {
   Comment("");
   if(indicadorHandle != INVALID_HANDLE) {
      IndicatorRelease(indicadorHandle);
      indicadorHandle = INVALID_HANDLE;
   }
}

void OnTick() {
   if(!RoboLigado) return;

   AtualizarZonas();
   SincronizarOrdensPendentes();
   ProcessarEntradas();
   AtualizarComentarioSg();
}

void OnTradeTransaction(const MqlTradeTransaction &trans,
                        const MqlTradeRequest &request,
                        const MqlTradeResult &result) {
   if(trans.type != TRADE_TRANSACTION_DEAL_ADD) return;
   if(trans.deal == 0) return;
   if(!HistoryDealSelect(trans.deal)) return;
   if(HistoryDealGetString(trans.deal, DEAL_SYMBOL) != _Symbol) return;
   if((long)HistoryDealGetInteger(trans.deal, DEAL_MAGIC) != MagicNumber) return;

   ENUM_DEAL_ENTRY entrada = (ENUM_DEAL_ENTRY)HistoryDealGetInteger(trans.deal, DEAL_ENTRY);
   string comentario = HistoryDealGetString(trans.deal, DEAL_COMMENT);
   ulong positionId = (ulong)HistoryDealGetInteger(trans.deal, DEAL_POSITION_ID);

   if(entrada == DEAL_ENTRY_IN) {
      MarcarZonaComoOperadaPorComentario(comentario);
      if(StringFind(comentario, "OB Mid Retest") >= 0) {
         if(LogDetalhado && OpsMgmtEnabled() && g_opsMgmtPendingEntry) {
            PrintFormat("OB EA SG: posicao rastreada id=%I64u | nivel=%d mao=%d lote=%.2f risco=%.2f",
                        positionId,
                        g_opsMgmtPendingLevel,
                        g_opsMgmtPendingHand,
                        g_opsMgmtPendingLots,
                        g_opsMgmtPendingStakeMoney);
         }
         TrackOpsTpPosition(positionId);
         RegisterOpsMgmtTrackedPosition(positionId);
         ultimaEntradaExecutada = TimeCurrent();
      }
      AtualizarComentarioSg();
      return;
   }

   if(entrada != DEAL_ENTRY_OUT && entrada != DEAL_ENTRY_OUT_BY)
      return;

   bool isOpsPosition = (StringFind(comentario, "OB Mid Retest") >= 0);
   if(!isOpsPosition)
      isOpsPosition = ConsumeTrackedOpsTpPosition(positionId);
   else
      ConsumeTrackedOpsTpPosition(positionId);
   if(!isOpsPosition)
      return;

   double mgmtStakeMoney = 0.0, mgmtProfitMoney = 0.0, mgmtLots = 0.0;
   int mgmtLevel = 1, mgmtHand = 1;
   bool hasMgmtTracked = ConsumeOpsMgmtTrackedPosition(positionId, mgmtStakeMoney, mgmtProfitMoney, mgmtLots, mgmtLevel, mgmtHand);

   ENUM_DEAL_REASON reason = (ENUM_DEAL_REASON)HistoryDealGetInteger(trans.deal, DEAL_REASON);
   double profit = HistoryDealGetDouble(trans.deal, DEAL_PROFIT) +
                   HistoryDealGetDouble(trans.deal, DEAL_SWAP) +
                   HistoryDealGetDouble(trans.deal, DEAL_COMMISSION);
   string resultValue = "draw";
   if(reason == DEAL_REASON_TP) resultValue = "win";
   else if(reason == DEAL_REASON_SL) resultValue = "loss";
   else if(profit > 0.0) resultValue = "win";
   else if(profit < 0.0) resultValue = "loss";

   if(resultValue == "win") g_opsScoreWins++;
   else if(resultValue == "loss") g_opsScoreLosses++;
   else g_opsScoreDraws++;

   if(OpsMgmtEnabled()) {
      g_opsMgmtLevel = mgmtLevel;
      g_opsMgmtHand = mgmtHand;
      if(hasMgmtTracked) {
         RegisterOpsMgmtLevelCount(MathMax(0, mgmtLevel - 1));
         AdvanceOpsMgmtFromClosedTrade(resultValue, mgmtStakeMoney, mgmtProfitMoney, mgmtLots);
      } else {
         ResetOpsMgmtCycle();
      }
      if(LogDetalhado) {
         PrintFormat("OB EA SG RESULT: %s | profit=%.2f | proximo=%s",
                     resultValue,
                     profit,
                     OpsMgmtStatusText());
      }
   }
   AtualizarComentarioSg();
}

bool DentroHorarioOperacao() {
   MqlDateTime agora;
   TimeToStruct(TimeCurrent(), agora);
   return (agora.hour >= HoraInicioOperacao);
}

datetime InicioDoDia(const datetime momento) {
   if(momento <= 0) return 0;

   MqlDateTime data;
   TimeToStruct(momento, data);
   data.hour = 0;
   data.min = 0;
   data.sec = 0;
   return StructToTime(data);
}

bool MesmaData(const datetime momentoA, const datetime momentoB) {
   if(momentoA <= 0 || momentoB <= 0) return false;
   return (InicioDoDia(momentoA) == InicioDoDia(momentoB));
}

bool HistoricoTemExecucaoHoje() {
   datetime inicioHoje = InicioDoDia(TimeCurrent());
   if(inicioHoje <= 0) return false;

   if(ultimoDiaHistoricoExecucao == inicioHoje) {
      return historicoTemExecucaoHoje;
   }

   historicoTemExecucaoHoje = false;
   ultimoDiaHistoricoExecucao = inicioHoje;

   if(!HistorySelect(inicioHoje, TimeCurrent())) {
      return false;
   }

   for(int i = HistoryDealsTotal() - 1; i >= 0; i--) {
      ulong ticket = HistoryDealGetTicket(i);
      if(ticket == 0) continue;
      if((long)HistoryDealGetInteger(ticket, DEAL_MAGIC) != MagicNumber) continue;
      if(HistoryDealGetString(ticket, DEAL_SYMBOL) != _Symbol) continue;
      if((ENUM_DEAL_ENTRY)HistoryDealGetInteger(ticket, DEAL_ENTRY) != DEAL_ENTRY_IN) continue;

      datetime horarioExecucao = (datetime)HistoryDealGetInteger(ticket, DEAL_TIME);
      if(MesmaData(horarioExecucao, TimeCurrent())) {
         historicoTemExecucaoHoje = true;
         return true;
      }
   }

   return false;
}

bool JaEntrouHoje() {
   datetime agora = TimeCurrent();
   if(MesmaData(ultimaEntradaExecutada, agora)) return true;
   return HistoricoTemExecucaoHoje();
}

string ExtrairNomeZonaDoComentario(const string comentario) {
   string nome = comentario;
   string prefixoBuy = "OB Mid Retest BUY ";
   string prefixoSell = "OB Mid Retest SELL ";

   if(StringFind(nome, prefixoBuy) == 0) {
      return StringSubstr(nome, StringLen(prefixoBuy));
   }
   if(StringFind(nome, prefixoSell) == 0) {
      return StringSubstr(nome, StringLen(prefixoSell));
   }
   return nome;
}

bool ZonaCanceladaHoje(const string nome) {
   if(nome == "") return false;

   for(int i = 0; i < ArraySize(zonasCanceladasDia); i++) {
      if(zonasCanceladasDia[i].nome != nome) continue;
      return MesmaData(zonasCanceladasDia[i].canceladaEm, TimeCurrent());
   }
   return false;
}

void RegistrarZonaCanceladaHoje(const string nome) {
   if(nome == "") return;

   for(int i = 0; i < ArraySize(zonasCanceladasDia); i++) {
      if(zonasCanceladasDia[i].nome != nome) continue;
      zonasCanceladasDia[i].canceladaEm = TimeCurrent();
      return;
   }

   int idx = ArraySize(zonasCanceladasDia);
   ArrayResize(zonasCanceladasDia, idx + 1);
   zonasCanceladasDia[idx].nome = nome;
   zonasCanceladasDia[idx].canceladaEm = TimeCurrent();
}

bool ZonaAindaValidaNoTempo(const SOrderBlockZona &zona) {
   if(zona.expiraEm <= 0) return true;

   int segundosBarra = PeriodSeconds(PERIOD_CURRENT);
   if(segundosBarra <= 0) segundosBarra = 60;
   return (TimeCurrent() <= (zona.expiraEm + segundosBarra));
}

bool OrdemCompativelComZona(const ENUM_ORDER_TYPE tipoOrdem, const double precoOrdem, const SOrderBlockZona &zona, const double toleranciaPreco) {
   if(!ZonaAindaValidaNoTempo(zona)) return false;

   int direcaoEsperada = (tipoOrdem == ORDER_TYPE_BUY_LIMIT ? 1 : (tipoOrdem == ORDER_TYPE_SELL_LIMIT ? -1 : 0));
   if(direcaoEsperada != 0 && zona.direcao != 0 && zona.direcao != direcaoEsperada) return false;

   bool mesmaFaixa = (MathAbs(zona.mid - precoOrdem) <= toleranciaPreco);
   bool precoDentroZona = (precoOrdem >= (zona.low - toleranciaPreco) &&
                           precoOrdem <= (zona.high + toleranciaPreco));
   return (mesmaFaixa && precoDentroZona);
}

int EncontrarZonaPorComentarioOuFaixa(const string comentario, const ENUM_ORDER_TYPE tipoOrdem, const double precoOrdem, const double toleranciaPreco) {
   for(int z = 0; z < ArraySize(zonas); z++) {
      if(StringFind(comentario, zonas[z].nome) >= 0 &&
         OrdemCompativelComZona(tipoOrdem, precoOrdem, zonas[z], toleranciaPreco)) {
         return z;
      }
   }

   int melhor = -1;
   double melhorDistancia = DBL_MAX;

   for(int z = 0; z < ArraySize(zonas); z++) {
      if(!OrdemCompativelComZona(tipoOrdem, precoOrdem, zonas[z], toleranciaPreco)) continue;

      double distanciaMid = MathAbs(zonas[z].mid - precoOrdem);
      if(melhor < 0 || distanciaMid < melhorDistancia) {
         melhor = z;
         melhorDistancia = distanciaMid;
      }
   }

   return melhor;
}

int EncontrarMelhorZonaLimit(const int idxZonaAtual, const MqlTick &tick, const double toleranciaPreco) {
   int melhor = -1;
   datetime melhorTempo = 0;

   for(int i = 0; i < ArraySize(zonas); i++) {
      if(i == idxZonaAtual) continue;
      if(zonas[i].operado || !zonas[i].armado || zonas[i].direcao == 0) continue;
      if(!ZonaAindaValidaNoTempo(zonas[i])) continue;
      if(ZonaCanceladaHoje(zonas[i].nome)) continue;

      if(zonas[i].direcao == 1) {
         if(tick.ask <= (zonas[i].mid + toleranciaPreco)) continue;
      } else if(zonas[i].direcao == -1) {
         if(tick.bid >= (zonas[i].mid - toleranciaPreco)) continue;
      }

      if(melhor < 0 || zonas[i].criadoEm > melhorTempo) {
         melhor = i;
         melhorTempo = zonas[i].criadoEm;
      }
   }

   return melhor;
}

double DistanciaPontos(const int pontos) {
   if(SymbolInfoString(_Symbol, SYMBOL_CURRENCY_PROFIT) == "BRL") {
      return (double)pontos;
   }
   return (double)pontos * SymbolInfoDouble(_Symbol, SYMBOL_POINT);
}

double NormalizarPreco(const double preco) {
   double tickSize = SymbolInfoDouble(_Symbol, SYMBOL_TRADE_TICK_SIZE);
   if(tickSize > 0) {
      return NormalizeDouble(MathRound(preco / tickSize) * tickSize, (int)SymbolInfoInteger(_Symbol, SYMBOL_DIGITS));
   }
   return NormalizeDouble(preco, (int)SymbolInfoInteger(_Symbol, SYMBOL_DIGITS));
}

double NormalizarVolume(const double volume) {
   double minLot = SymbolInfoDouble(_Symbol, SYMBOL_VOLUME_MIN);
   double maxLot = SymbolInfoDouble(_Symbol, SYMBOL_VOLUME_MAX);
   double step = SymbolInfoDouble(_Symbol, SYMBOL_VOLUME_STEP);
   if(step <= 0) step = minLot;
   if(step <= 0) step = 0.01;

   double ajustado = volume;
   if(maxLot > 0) ajustado = MathMin(ajustado, maxLot);
   if(minLot > 0) ajustado = MathMax(ajustado, minLot);
   ajustado = MathFloor(ajustado / step) * step;
   int digitsVol = 2;
   if(step > 0) {
      double tmp = step;
      digitsVol = 0;
      while(digitsVol < 8 && MathAbs(tmp - MathRound(tmp)) > 1e-8) {
         tmp *= 10.0;
         digitsVol++;
      }
   }
   return NormalizeDouble(ajustado, digitsVol);
}

double CalcularLoteAjustadoPorMargem(const ENUM_ORDER_TYPE tipo, const double precoEntrada, const double volumeDesejado) {
   double volume = NormalizarVolume(volumeDesejado);
   double minLot = SymbolInfoDouble(_Symbol, SYMBOL_VOLUME_MIN);
   double step = SymbolInfoDouble(_Symbol, SYMBOL_VOLUME_STEP);
   if(step <= 0) step = (minLot > 0 ? minLot : 0.01);

   double margemLivre = AccountInfoDouble(ACCOUNT_FREEMARGIN);
   if(margemLivre <= 0) return 0.0;

   for(int tent = 0; tent < 200 && volume > 0; tent++) {
      double margem = 0.0;
      if(OrderCalcMargin(tipo, _Symbol, volume, precoEntrada, margem) && margem > 0 && margem <= margemLivre) {
         return volume;
      }
      volume = NormalizarVolume(volume - step);
      if(minLot > 0 && volume < minLot - 1e-8) break;
   }
   return 0.0;
}

bool NomePassaFiltro(const string nome) {
   if(FiltroNomeObjeto == "") return true;
   string n = nome;
   string f = FiltroNomeObjeto;
   StringToUpper(n);
   StringToUpper(f);
   return (StringFind(n, f) >= 0);
}

string TrimTexto(string texto) {
   StringTrimLeft(texto);
   StringTrimRight(texto);
   return texto;
}

bool LerRetangulo(const string nome, double &low, double &high, datetime &criadoEm, datetime &expiraEm) {
   if(ObjectFind(0, nome) < 0) return false;
   if((ENUM_OBJECT)ObjectGetInteger(0, nome, OBJPROP_TYPE) != OBJ_RECTANGLE) return false;

   datetime t1 = (datetime)ObjectGetInteger(0, nome, OBJPROP_TIME, 0);
   datetime t2 = (datetime)ObjectGetInteger(0, nome, OBJPROP_TIME, 1);
   double p1 = ObjectGetDouble(0, nome, OBJPROP_PRICE, 0);
   double p2 = ObjectGetDouble(0, nome, OBJPROP_PRICE, 1);

   if(p1 <= 0 || p2 <= 0) return false;

   low = MathMin(p1, p2);
   high = MathMax(p1, p2);
   criadoEm = (t1 > 0 && t2 > 0 ? MathMin(t1, t2) : TimeCurrent());
   expiraEm = (t1 > 0 && t2 > 0 ? MathMax(t1, t2) : 0);
   return (high > low);
}

bool LerLinhaOrderBlock(const string nome, string &chave, int &tipoLinha, double &preco, datetime &criadoEm, datetime &expiraEm) {
   if(ObjectFind(0, nome) < 0) return false;
   if((ENUM_OBJECT)ObjectGetInteger(0, nome, OBJPROP_TYPE) != OBJ_TREND) return false;

   string upper = nome;
   StringToUpper(upper);

   string palavra = "";
   int pos = StringFind(upper, "EXTREME");
   tipoLinha = 1;
   if(pos < 0) {
      pos = StringFind(upper, "MIDDLE");
      tipoLinha = 2;
      if(pos < 0) {
         pos = StringFind(upper, "SUPRES");
         tipoLinha = 3;
      }
   }
   if(pos < 0) return false;

   if(tipoLinha == 1) palavra = "EXTREME";
   else if(tipoLinha == 2) palavra = "MIDDLE";
   else palavra = "SUPRES";

   datetime t1 = (datetime)ObjectGetInteger(0, nome, OBJPROP_TIME, 0);
   datetime t2 = (datetime)ObjectGetInteger(0, nome, OBJPROP_TIME, 1);
   double p1 = ObjectGetDouble(0, nome, OBJPROP_PRICE, 0);
   double p2 = ObjectGetDouble(0, nome, OBJPROP_PRICE, 1);
   if(p1 <= 0 && p2 <= 0) return false;

   preco = (p1 > 0 ? p1 : p2);
   criadoEm = (t1 > 0 && t2 > 0 ? MathMin(t1, t2) : TimeCurrent());
   expiraEm = (t1 > 0 && t2 > 0 ? MathMax(t1, t2) : 0);
   string prefixo = TrimTexto(StringSubstr(nome, 0, pos));
   string sufixo = TrimTexto(StringSubstr(nome, pos + StringLen(palavra)));
   if(StringLen(prefixo) > 0 && StringGetCharacter(prefixo, StringLen(prefixo) - 1) == 'i') {
      prefixo = TrimTexto(StringSubstr(prefixo, 0, StringLen(prefixo) - 1));
   }
   chave = TrimTexto(prefixo + " OB " + sufixo);
   return (chave != "");
}

int EncontrarZona(const string nome) {
   for(int i = 0; i < ArraySize(zonas); i++) {
      if(zonas[i].nome == nome) return i;
   }
   return -1;
}

void RemoverZona(const int idx) {
   int n = ArraySize(zonas);
   if(idx < 0 || idx >= n) return;
   for(int i = idx; i < n - 1; i++) {
      zonas[i] = zonas[i + 1];
   }
   ArrayResize(zonas, n - 1);
}

void AtualizarZonas() {
   MqlTick tick;
   if(!SymbolInfoTick(_Symbol, tick) || tick.time == 0) return;
   double precoMedio = ((tick.ask > 0 && tick.bid > 0) ? (tick.ask + tick.bid) * 0.5 : tick.last);
   if(precoMedio <= 0) return;

   for(int i = 0; i < ArraySize(zonas); i++) {
      zonas[i].vistoPorUltimo = 0;
   }

   int total = ObjectsTotal(0, -1, -1);
   int retangulosLidos = 0;
   int gruposLinhasLidos = 0;
   SLinhaOBTemp linhas[];
   for(int i = 0; i < total; i++) {
      string nome = ObjectName(0, i, -1, -1);
      if(nome == "" || !NomePassaFiltro(nome)) continue;

      double low = 0, high = 0;
      datetime criadoEm = 0;
      datetime expiraEm = 0;
      if(LerRetangulo(nome, low, high, criadoEm, expiraEm)) {
         retangulosLidos++;

         int idx = EncontrarZona(nome);
         if(idx < 0) {
            idx = ArraySize(zonas);
            ArrayResize(zonas, idx + 1);
            zonas[idx].nome = nome;
            zonas[idx].afastamentoOk = false;
            zonas[idx].operado = false;
            zonas[idx].armado = false;
            zonas[idx].expiraEm = 0;
            zonas[idx].direcao = 0;
            zonas[idx].aguardandoConfirmacao = false;
            zonas[idx].barraToque = 0;
            zonas[idx].lowNoToque = 0;
            zonas[idx].midNoToque = 0;
            zonas[idx].highNoToque = 0;
            zonas[idx].direcaoNoToque = 0;
            // #region debug-point A:zona-nova-retangulo
            DebugReport("A", "ea_orderblock_retorno.mq5:AtualizarZonas", "zona-nova-retangulo", StringFormat("{\"nome\":\"%s\",\"criadoEm\":%I64d,\"low\":%.5f,\"high\":%.5f}", DebugEscape(nome), (long)criadoEm, low, high));
            // #endregion
         }

         zonas[idx].criadoEm = criadoEm;
         zonas[idx].expiraEm = expiraEm;
         zonas[idx].vistoPorUltimo = TimeCurrent();
         zonas[idx].low = low;
         zonas[idx].high = high;
         zonas[idx].mid = (low + high) * 0.5;

         if(zonas[idx].direcao == 0) {
            if(precoMedio > zonas[idx].high) zonas[idx].direcao = 1;
            else if(precoMedio < zonas[idx].low) zonas[idx].direcao = -1;
         }

         if(zonas[idx].direcao == 1) {
            if(precoMedio > zonas[idx].high) zonas[idx].afastamentoOk = true;
         } else if(zonas[idx].direcao == -1) {
            if(precoMedio < zonas[idx].low) zonas[idx].afastamentoOk = true;
         }
         zonas[idx].armado = (!ExigirPrecoSaiaDaZonaAntes || zonas[idx].afastamentoOk);
         continue;
      }

      string chave = "";
      int tipoLinha = 0;
      double precoLinha = 0;
      datetime expiraLinha = 0;
      if(!LerLinhaOrderBlock(nome, chave, tipoLinha, precoLinha, criadoEm, expiraLinha)) continue;

      int linhaIdx = -1;
      for(int j = 0; j < ArraySize(linhas); j++) {
         if(linhas[j].chave == chave) {
            linhaIdx = j;
            break;
         }
      }

      if(linhaIdx < 0) {
         linhaIdx = ArraySize(linhas);
         ArrayResize(linhas, linhaIdx + 1);
         linhas[linhaIdx].chave = chave;
         linhas[linhaIdx].criadoEm = criadoEm;
         linhas[linhaIdx].expiraEm = expiraLinha;
         linhas[linhaIdx].vistoPorUltimo = TimeCurrent();
         linhas[linhaIdx].extreme = 0;
         linhas[linhaIdx].middle = 0;
         linhas[linhaIdx].supres = 0;
         linhas[linhaIdx].hasExtreme = false;
         linhas[linhaIdx].hasMiddle = false;
         linhas[linhaIdx].hasSupRes = false;
         // #region debug-point A:grupo-linha-novo
         DebugReport("A", "ea_orderblock_retorno.mq5:AtualizarZonas", "grupo-linha-novo", StringFormat("{\"chave\":\"%s\",\"nomeObjeto\":\"%s\",\"criadoEm\":%I64d}", DebugEscape(chave), DebugEscape(nome), (long)criadoEm));
         // #endregion
      }

      if(criadoEm > 0 && (linhas[linhaIdx].criadoEm == 0 || criadoEm < linhas[linhaIdx].criadoEm))
         linhas[linhaIdx].criadoEm = criadoEm;
      if(expiraLinha > 0 && expiraLinha > linhas[linhaIdx].expiraEm)
         linhas[linhaIdx].expiraEm = expiraLinha;
      linhas[linhaIdx].vistoPorUltimo = TimeCurrent();

      if(tipoLinha == 1) {
         linhas[linhaIdx].extreme = precoLinha;
         linhas[linhaIdx].hasExtreme = true;
      } else if(tipoLinha == 2) {
         linhas[linhaIdx].middle = precoLinha;
         linhas[linhaIdx].hasMiddle = true;
      } else if(tipoLinha == 3) {
         linhas[linhaIdx].supres = precoLinha;
         linhas[linhaIdx].hasSupRes = true;
      }
   }

   if(retangulosLidos == 0) {
      for(int i = 0; i < ArraySize(linhas); i++) {
         if(!linhas[i].hasMiddle) continue;

         double lowLinha = linhas[i].middle;
         double highLinha = linhas[i].middle;
         if(linhas[i].hasExtreme) {
            lowLinha = MathMin(lowLinha, linhas[i].extreme);
            highLinha = MathMax(highLinha, linhas[i].extreme);
         }
         if(linhas[i].hasSupRes) {
            lowLinha = MathMin(lowLinha, linhas[i].supres);
            highLinha = MathMax(highLinha, linhas[i].supres);
         }
         if(!(highLinha > lowLinha)) continue;
         gruposLinhasLidos++;

         int idx = EncontrarZona(linhas[i].chave);
         if(idx < 0) {
            idx = ArraySize(zonas);
            ArrayResize(zonas, idx + 1);
            zonas[idx].nome = linhas[i].chave;
            zonas[idx].afastamentoOk = false;
            zonas[idx].operado = false;
            zonas[idx].armado = false;
            zonas[idx].expiraEm = 0;
            zonas[idx].direcao = 0;
            zonas[idx].aguardandoConfirmacao = false;
            zonas[idx].barraToque = 0;
            zonas[idx].lowNoToque = 0;
            zonas[idx].midNoToque = 0;
            zonas[idx].highNoToque = 0;
            zonas[idx].direcaoNoToque = 0;
            // #region debug-point A:zona-nova-linhas
            DebugReport("A", "ea_orderblock_retorno.mq5:AtualizarZonas", "zona-nova-linhas", StringFormat("{\"nome\":\"%s\",\"criadoEm\":%I64d,\"low\":%.5f,\"mid\":%.5f,\"high\":%.5f}", DebugEscape(linhas[i].chave), (long)linhas[i].criadoEm, lowLinha, linhas[i].middle, highLinha));
            // #endregion
         }

         zonas[idx].criadoEm = linhas[i].criadoEm;
         zonas[idx].expiraEm = linhas[i].expiraEm;
         zonas[idx].vistoPorUltimo = linhas[i].vistoPorUltimo;
         zonas[idx].low = lowLinha;
         zonas[idx].high = highLinha;
         zonas[idx].mid = linhas[i].middle;

         if(zonas[idx].direcao == 0) {
            if(precoMedio > zonas[idx].high) zonas[idx].direcao = 1;
            else if(precoMedio < zonas[idx].low) zonas[idx].direcao = -1;
         }

         if(zonas[idx].direcao == 1) {
            if(precoMedio > zonas[idx].high) zonas[idx].afastamentoOk = true;
         } else if(zonas[idx].direcao == -1) {
            if(precoMedio < zonas[idx].low) zonas[idx].afastamentoOk = true;
         }
         zonas[idx].armado = (!ExigirPrecoSaiaDaZonaAntes || zonas[idx].afastamentoOk);
      }
   }

   for(int i = ArraySize(zonas) - 1; i >= 0; i--) {
      if(zonas[i].vistoPorUltimo == 0) {
         // #region debug-point A:zona-removida-scan
         DebugReport("A", "ea_orderblock_retorno.mq5:AtualizarZonas", "zona-removida-scan", StringFormat("{\"nome\":\"%s\",\"low\":%.5f,\"mid\":%.5f,\"high\":%.5f,\"dir\":%d}", DebugEscape(zonas[i].nome), zonas[i].low, zonas[i].mid, zonas[i].high, zonas[i].direcao));
         // #endregion
         RemoverZona(i);
      }
   }

   static datetime ultimoLog = 0;
   bool emitirLog = false;
   if(!diagnosticoInicialEmitido) emitirLog = true;
   else if(LogDetalhado && (TimeCurrent() - ultimoLog >= 30)) emitirLog = true;

   if(emitirLog) {
      // #region debug-point A:zonas
      DebugReport("A", "ea_orderblock_retorno.mq5:AtualizarZonas", "zonas-scan", StringFormat("{\"zonas\":%d,\"retangulos\":%d,\"gruposLinhas\":%d,\"objetos\":%d,\"precoMedio\":%.5f}", ArraySize(zonas), retangulosLidos, gruposLinhasLidos, ObjectsTotal(0, -1, -1), precoMedio));
      // #endregion
      Print("OB EA: zonas monitoradas = ", ArraySize(zonas), " | retangulos lidos = ", retangulosLidos, " | grupos de linhas lidos = ", gruposLinhasLidos, " | objetos no grafico = ", ObjectsTotal(0, -1, -1));
      int limite = MathMin(3, ArraySize(zonas));
      for(int z = 0; z < limite; z++) {
         // #region debug-point A:zona-item
         DebugReport("A", "ea_orderblock_retorno.mq5:AtualizarZonas:item", "zona-item", StringFormat("{\"idx\":%d,\"nome\":\"%s\",\"dir\":%d,\"foraZona\":%s,\"armada\":%s,\"low\":%.5f,\"mid\":%.5f,\"high\":%.5f}", z, DebugEscape(zonas[z].nome), zonas[z].direcao, (zonas[z].afastamentoOk ? "true" : "false"), (zonas[z].armado ? "true" : "false"), zonas[z].low, zonas[z].mid, zonas[z].high));
         // #endregion
         PrintFormat("OB EA ZONA[%d]: nome=%s dir=%d foraZona=%s armada=%s low=%.2f mid=%.2f high=%.2f",
                     z,
                     zonas[z].nome,
                     zonas[z].direcao,
                     (zonas[z].afastamentoOk ? "true" : "false"),
                     (zonas[z].armado ? "true" : "false"),
                     zonas[z].low,
                     zonas[z].mid,
                     zonas[z].high);
      }
      ultimoLog = TimeCurrent();
      diagnosticoInicialEmitido = true;
      if(ArraySize(zonas) == 0) {
         Print("OB EA: nenhum retangulo do indicador foi reconhecido ainda. Se o indicador estiver desenhando blocos visuais, o proximo passo e ampliar a leitura para outros tipos de objeto.");
         if(LogObjetosIndicador) {
            LogObjetosDoGrafico();
         }
      }
   }
}

void LogObjetosDoGrafico() {
   int total = ObjectsTotal(0, -1, -1);
   int limite = MathMin(total, MathMax(1, MaxObjetosParaLog));
   Print("OB EA DIAG: listando ", limite, " de ", total, " objetos do grafico.");

   for(int i = 0; i < limite; i++) {
      string nome = ObjectName(0, i, -1, -1);
      if(nome == "") continue;

      ENUM_OBJECT tipo = (ENUM_OBJECT)ObjectGetInteger(0, nome, OBJPROP_TYPE);
      datetime t1 = (datetime)ObjectGetInteger(0, nome, OBJPROP_TIME, 0);
      datetime t2 = (datetime)ObjectGetInteger(0, nome, OBJPROP_TIME, 1);
      double p1 = ObjectGetDouble(0, nome, OBJPROP_PRICE, 0);
      double p2 = ObjectGetDouble(0, nome, OBJPROP_PRICE, 1);
      color cor = (color)ObjectGetInteger(0, nome, OBJPROP_COLOR);

      PrintFormat("OB EA OBJ[%d]: nome=%s | tipo=%s | t1=%s | t2=%s | p1=%.5f | p2=%.5f | cor=%d",
                  i,
                  nome,
                  EnumToString(tipo),
                  TimeToString(t1, TIME_DATE|TIME_MINUTES),
                  TimeToString(t2, TIME_DATE|TIME_MINUTES),
                  p1,
                  p2,
                  (int)cor);
   }
}

bool ExistePosicaoOuOrdemEA() {
   if(PermitirApenasUmaPosicao) {
      for(int i = PositionsTotal() - 1; i >= 0; i--) {
         ulong ticket = PositionGetTicket(i);
         if(ticket == 0) continue;
         if(PositionGetInteger(POSITION_MAGIC) != MagicNumber) continue;
         if(PositionGetString(POSITION_SYMBOL) != _Symbol) continue;
         return true;
      }

      for(int i = OrdersTotal() - 1; i >= 0; i--) {
         ulong ticket = OrderGetTicket(i);
         if(ticket == 0) continue;
         if(!OrderSelect(ticket)) continue;
         if(OrderGetInteger(ORDER_MAGIC) != MagicNumber) continue;
         if(OrderGetString(ORDER_SYMBOL) != _Symbol) continue;

         ENUM_ORDER_TYPE tipo = (ENUM_ORDER_TYPE)OrderGetInteger(ORDER_TYPE);
         if(tipo == ORDER_TYPE_BUY_LIMIT || tipo == ORDER_TYPE_SELL_LIMIT ||
            tipo == ORDER_TYPE_BUY_STOP || tipo == ORDER_TYPE_SELL_STOP) {
            return true;
         }
      }
   }
   return false;
}

bool ExisteOrdemPendenteParaZona(const SOrderBlockZona &zona) {
   double tolZona = DistanciaPontos(ToleranciaMudancaZonaPontos);

   for(int i = OrdersTotal() - 1; i >= 0; i--) {
      ulong ticket = OrderGetTicket(i);
      if(ticket == 0) continue;
      if(!OrderSelect(ticket)) continue;
      if(OrderGetInteger(ORDER_MAGIC) != MagicNumber) continue;
      if(OrderGetString(ORDER_SYMBOL) != _Symbol) continue;

      ENUM_ORDER_TYPE tipo = (ENUM_ORDER_TYPE)OrderGetInteger(ORDER_TYPE);
      if(tipo != ORDER_TYPE_BUY_LIMIT && tipo != ORDER_TYPE_SELL_LIMIT) continue;

      string comentario = OrderGetString(ORDER_COMMENT);
      double precoOrdem = OrderGetDouble(ORDER_PRICE_OPEN);
      if((StringFind(comentario, zona.nome) >= 0 || OrdemCompativelComZona(tipo, precoOrdem, zona, tolZona)) &&
         OrdemCompativelComZona(tipo, precoOrdem, zona, tolZona)) return true;
   }
   return false;
}

void SincronizarOrdensPendentes() {
   double tolZona = DistanciaPontos(ToleranciaMudancaZonaPontos);
   double tolToque = DistanciaPontos(ToleranciaToqueMidPontos);
   MqlTick tick;
   bool temTick = SymbolInfoTick(_Symbol, tick) && tick.time != 0 && tick.ask > 0 && tick.bid > 0;

   for(int i = OrdersTotal() - 1; i >= 0; i--) {
      ulong ticket = OrderGetTicket(i);
      if(ticket == 0) continue;
      if(!OrderSelect(ticket)) continue;
      if(OrderGetInteger(ORDER_MAGIC) != MagicNumber) continue;
      if(OrderGetString(ORDER_SYMBOL) != _Symbol) continue;

      ENUM_ORDER_TYPE tipo = (ENUM_ORDER_TYPE)OrderGetInteger(ORDER_TYPE);
      if(tipo != ORDER_TYPE_BUY_LIMIT && tipo != ORDER_TYPE_SELL_LIMIT) continue;

      string comentario = OrderGetString(ORDER_COMMENT);
      double precoOrdem = OrderGetDouble(ORDER_PRICE_OPEN);
      int idxZona = EncontrarZonaPorComentarioOuFaixa(comentario, tipo, precoOrdem, tolZona);

      // #region debug-point B:sync-match
      DebugReport("B", "ea_orderblock_retorno.mq5:SincronizarOrdensPendentes", "sync-match", StringFormat("{\"ticket\":%I64u,\"comentario\":\"%s\",\"idxZona\":%d,\"zonas\":%d,\"precoOrdem\":%.5f,\"tolZona\":%.5f}", ticket, DebugEscape(comentario), idxZona, ArraySize(zonas), precoOrdem, tolZona));
      // #endregion

      bool remover = false;
      string motivoRemocao = "order-block-inexistente";
      if(idxZona < 0) {
         remover = true;
      } else if(UsarOrdemLimitNoMid && temTick) {
         int idxNovaZona = EncontrarMelhorZonaLimit(idxZona, tick, tolToque);
         if(idxNovaZona >= 0 && zonas[idxNovaZona].criadoEm > zonas[idxZona].criadoEm) {
            remover = true;
            motivoRemocao = "nova-zona-mais-recente";
         }
      }

      if(remover) {
         string nomeZona = (idxZona >= 0 ? zonas[idxZona].nome : ExtrairNomeZonaDoComentario(comentario));
         // #region debug-point B:sync-remove
         DebugReport("B", "ea_orderblock_retorno.mq5:SincronizarOrdensPendentes", "sync-remove", StringFormat("{\"ticket\":%I64u,\"comentario\":\"%s\",\"nomeZona\":\"%s\",\"idxZona\":%d,\"motivo\":\"%s\"}", ticket, DebugEscape(comentario), DebugEscape(nomeZona), idxZona, DebugEscape(motivoRemocao)));
         // #endregion
         RegistrarZonaCanceladaHoje(nomeZona);
         if(LogDetalhado) {
            PrintFormat("OB EA: removendo pendente | ticket=%I64u | comentario=%s | motivo=%s | zonaBloqueadaHoje=%s",
                       ticket, comentario, motivoRemocao, nomeZona);
         }
         trade.OrderDelete(ticket);
      } else if(LogDetalhado) {
         static datetime ultimoLogManter = 0;
         if(TimeCurrent() - ultimoLogManter >= 30) {
            // #region debug-point B:sync-keep
            DebugReport("B", "ea_orderblock_retorno.mq5:SincronizarOrdensPendentes", "sync-keep", StringFormat("{\"ticket\":%I64u,\"comentario\":\"%s\",\"zona\":\"%s\"}", ticket, DebugEscape(comentario), DebugEscape(zonas[idxZona].nome)));
            // #endregion
            PrintFormat("OB EA: mantendo pendente ativa enquanto o order block existir | ticket=%I64u | comentario=%s",
                       ticket, comentario);
            ultimoLogManter = TimeCurrent();
         }
      }
   }

   // Se a pendente SG ficou orfa (limit cancelada sem fill), libera para o proximo ciclo.
   if(g_opsMgmtPendingEntry && !ExistePosicaoOuOrdemEA()) {
      if(LogDetalhado) {
         Print("OB EA SG: pendencia de entrada limpa (sem posicao/ordem aberta).");
      }
      g_opsMgmtPendingEntry = false;
   }
}

void MarcarZonaComoOperadaPorComentario(const string comentario) {
   if(comentario == "") return;
   for(int i = 0; i < ArraySize(zonas); i++) {
      if(StringFind(comentario, zonas[i].nome) >= 0) {
         zonas[i].operado = true;
         zonas[i].aguardandoConfirmacao = false;
         ultimaEntradaExecutada = TimeCurrent();
         ultimoDiaHistoricoExecucao = InicioDoDia(ultimaEntradaExecutada);
         historicoTemExecucaoHoje = true;
         if(LogDetalhado) {
            PrintFormat("OB EA: zona marcada como operada apos execucao | Zona=%s | comentario=%s",
                        zonas[i].nome, comentario);
         }
         return;
      }
   }
}

void ProcessarEntradas() {
   if(ExistePosicaoOuOrdemEA()) return;
   if(!DentroHorarioOperacao()) {
      static datetime ultimoHorarioDebug = 0;
      if(TimeCurrent() - ultimoHorarioDebug >= 60) {
         // #region debug-point B:horario
         DebugReport("B", "ea_orderblock_retorno.mq5:ProcessarEntradas", "fora-horario", StringFormat("{\"agora\":%I64d,\"horaInicio\":%d}", (long)TimeCurrent(), HoraInicioOperacao));
         // #endregion
         ultimoHorarioDebug = TimeCurrent();
      }
      return;
   }
   if(UmaEntradaPorDia && JaEntrouHoje() && !OpsMgmtCycleAtivo()) return;

   MqlTick tick;
   if(!SymbolInfoTick(_Symbol, tick) || tick.time == 0) return;
   if(tick.ask <= 0 || tick.bid <= 0) return;
   double tol = DistanciaPontos(ToleranciaToqueMidPontos);

   MqlRates atual[];
   ArraySetAsSeries(atual, true);
   double candleHigh = tick.ask;
   double candleLow = tick.bid;
   if(CopyRates(_Symbol, PERIOD_CURRENT, 0, 1, atual) > 0) {
      candleHigh = atual[0].high;
      candleLow = atual[0].low;
   }
   datetime barraAtual = (ArraySize(atual) > 0 ? atual[0].time : 0);
   double tolMudancaZona = DistanciaPontos(ToleranciaMudancaZonaPontos);

   int melhor = -1;
   datetime melhorTempo = 0;

   for(int i = 0; i < ArraySize(zonas); i++) {
      if(zonas[i].operado || !zonas[i].armado || zonas[i].direcao == 0) continue;
      if(!ZonaAindaValidaNoTempo(zonas[i])) continue;
      if(ZonaCanceladaHoje(zonas[i].nome)) continue;

      if(UsarOrdemLimitNoMid) {
         if((zonas[i].direcao == 1 && tick.ask <= (zonas[i].mid + tol)) ||
            (zonas[i].direcao == -1 && tick.bid >= (zonas[i].mid - tol))) {
            continue;
         }
         if(ExisteOrdemPendenteParaZona(zonas[i])) continue;
         if(melhor < 0 || zonas[i].criadoEm > melhorTempo) {
            melhor = i;
            melhorTempo = zonas[i].criadoEm;
         }
         continue;
      }

      if(ConfirmarRetornoNoProximoCandle && zonas[i].aguardandoConfirmacao && barraAtual > 0 && barraAtual > zonas[i].barraToque) {
         bool mesmaDirecao = (zonas[i].direcao == zonas[i].direcaoNoToque);
         bool mesmaZona = (MathAbs(zonas[i].low - zonas[i].lowNoToque) <= tolMudancaZona &&
                           MathAbs(zonas[i].mid - zonas[i].midNoToque) <= tolMudancaZona &&
                           MathAbs(zonas[i].high - zonas[i].highNoToque) <= tolMudancaZona);

         if(mesmaDirecao && mesmaZona) {
            if(melhor < 0 || zonas[i].criadoEm > melhorTempo) {
               melhor = i;
               melhorTempo = zonas[i].criadoEm;
            }
         } else if(LogDetalhado) {
            PrintFormat("OB EA CONFIRMACAO INVALIDADA: Zona=%s | dirAtual=%d dirToque=%d | lowAtual=%.2f lowToque=%.2f | midAtual=%.2f midToque=%.2f | highAtual=%.2f highToque=%.2f",
                        zonas[i].nome,
                        zonas[i].direcao,
                        zonas[i].direcaoNoToque,
                        zonas[i].low,
                        zonas[i].lowNoToque,
                        zonas[i].mid,
                        zonas[i].midNoToque,
                        zonas[i].high,
                        zonas[i].highNoToque);
         }

         zonas[i].aguardandoConfirmacao = false;
         zonas[i].barraToque = 0;
         continue;
      }

      bool tocarMid = false;
      if(zonas[i].direcao == 1) {
         tocarMid = (MathAbs(tick.ask - zonas[i].mid) <= tol &&
                     candleLow <= (zonas[i].mid + tol) &&
                     candleHigh >= (zonas[i].mid - tol));
      } else if(zonas[i].direcao == -1) {
         tocarMid = (MathAbs(tick.bid - zonas[i].mid) <= tol &&
                     candleHigh >= (zonas[i].mid - tol) &&
                     candleLow <= (zonas[i].mid + tol));
      }

      if(!tocarMid) continue;
      if(ConfirmarRetornoNoProximoCandle) {
         zonas[i].aguardandoConfirmacao = true;
         zonas[i].barraToque = barraAtual;
         zonas[i].lowNoToque = zonas[i].low;
         zonas[i].midNoToque = zonas[i].mid;
         zonas[i].highNoToque = zonas[i].high;
         zonas[i].direcaoNoToque = zonas[i].direcao;
         if(LogDetalhado) {
            PrintFormat("OB EA TOQUE REGISTRADO: Zona=%s | dir=%d | barra=%s | low=%.2f mid=%.2f high=%.2f",
                        zonas[i].nome,
                        zonas[i].direcao,
                        TimeToString(barraAtual, TIME_DATE|TIME_MINUTES),
                        zonas[i].low,
                        zonas[i].mid,
                        zonas[i].high);
         }
         continue;
      }
      if(melhor < 0 || zonas[i].criadoEm > melhorTempo) {
         melhor = i;
         melhorTempo = zonas[i].criadoEm;
      }
   }

   if(melhor < 0) {
      static datetime ultimoSemCandidatoDebug = 0;
      if(TimeCurrent() - ultimoSemCandidatoDebug >= 30) {
         // #region debug-point C:no-candidate
         DebugReport("C", "ea_orderblock_retorno.mq5:ProcessarEntradas", "sem-candidato", StringFormat("{\"zonas\":%d,\"tickAsk\":%.5f,\"tickBid\":%.5f,\"tol\":%.5f,\"usarLimitMid\":%s}", ArraySize(zonas), tick.ask, tick.bid, tol, (UsarOrdemLimitNoMid ? "true" : "false")));
         // #endregion
         ultimoSemCandidatoDebug = TimeCurrent();
      }
   }

   if(melhor >= 0) {
      // #region debug-point C:candidate
      DebugReport("C", "ea_orderblock_retorno.mq5:ProcessarEntradas", "candidato-selecionado", StringFormat("{\"idx\":%d,\"nome\":\"%s\",\"dir\":%d,\"low\":%.5f,\"mid\":%.5f,\"high\":%.5f}", melhor, DebugEscape(zonas[melhor].nome), zonas[melhor].direcao, zonas[melhor].low, zonas[melhor].mid, zonas[melhor].high));
      // #endregion
      if(EnviarOrdemZona(zonas[melhor])) {
         zonas[melhor].aguardandoConfirmacao = false;
         if(!UsarOrdemLimitNoMid) {
            zonas[melhor].operado = true;
         }
      } else if(ultimaFalhaSemMargem && MarcarZonaSemMargemComoOperada) {
         zonas[melhor].operado = true;
         zonas[melhor].aguardandoConfirmacao = false;
      }
   }
}

bool EnviarOrdemZona(const SOrderBlockZona &zona) {
   ultimaFalhaSemMargem = false;
   MqlTick tick;
   if(!SymbolInfoTick(_Symbol, tick) || tick.time == 0) return false;
   double tol = DistanciaPontos(ToleranciaToqueMidPontos);

   double entrada = 0;
   double sl = 0;
   double tp = 0;
   bool ok = false;
   double loteOrdem = Lote;
   double expectedTpMoney = 0.0;
   double expectedSlMoney = 0.0;

   double distGain = DistanciaPontos(GainPontos);
   double distLoss = DistanciaPontos(LossPontos);
   bool executarAgoraNoMid = false;

   if(zona.direcao == 1) {
      executarAgoraNoMid = (MathAbs(tick.ask - zona.mid) <= tol);
      entrada = (UsarOrdemLimitNoMid && !executarAgoraNoMid ? NormalizarPreco(zona.mid) : (tick.ask > 0 ? tick.ask : tick.last));
      if(!UsarOrdemLimitNoMid && MathAbs(entrada - zona.mid) > tol) {
         if(LogDetalhado) {
            PrintFormat("OB EA: execucao ignorada fora do mid | Zona=%s | ask=%.2f | mid=%.2f | tol=%.2f",
                        zona.nome, entrada, zona.mid, tol);
         }
         return false;
      }
      if(!ResolveOpsLots(ORDER_TYPE_BUY, entrada, loteOrdem, expectedTpMoney, expectedSlMoney)) {
         ultimaFalhaSemMargem = true;
         Print("OB EA: falha ao calcular lote SG/BUY na zona ", zona.nome);
         return false;
      }
      if(AjustarLotePorMargem) loteOrdem = CalcularLoteAjustadoPorMargem(ORDER_TYPE_BUY, entrada, loteOrdem);
      else loteOrdem = NormalizarVolume(loteOrdem);
      if(loteOrdem <= 0) {
         ultimaFalhaSemMargem = true;
         Print("OB EA: sem margem para BUY na zona ", zona.nome, " com o lote minimo do ativo.");
         return false;
      }
      sl = NormalizarPreco(entrada - distLoss);
      tp = NormalizarPreco(entrada + distGain);
      if(UsarOrdemLimitNoMid && !executarAgoraNoMid) {
         if(tick.ask <= entrada) {
            if(LogDetalhado) {
               PrintFormat("OB EA: BUY_LIMIT ignorada porque preco ja esta no/abaixo do mid | Zona=%s | ask=%.2f | mid=%.2f",
                           zona.nome, tick.ask, entrada);
            }
            return false;
         }
         // #region debug-point C:send-buy-limit
         DebugReport("C", "ea_orderblock_retorno.mq5:EnviarOrdemZona", "enviar-buy-limit", StringFormat("{\"zona\":\"%s\",\"entry\":%.5f,\"ask\":%.5f,\"mid\":%.5f,\"sl\":%.5f,\"tp\":%.5f}", DebugEscape(zona.nome), entrada, tick.ask, zona.mid, sl, tp));
         // #endregion
         ok = trade.BuyLimit(loteOrdem, entrada, _Symbol, sl, tp, ORDER_TIME_GTC, 0, "OB Mid Retest BUY " + zona.nome);
      } else {
         // #region debug-point C:send-buy-market
         DebugReport("C", "ea_orderblock_retorno.mq5:EnviarOrdemZona", "enviar-buy-market", StringFormat("{\"zona\":\"%s\",\"entry\":%.5f,\"ask\":%.5f,\"mid\":%.5f,\"sl\":%.5f,\"tp\":%.5f}", DebugEscape(zona.nome), entrada, tick.ask, zona.mid, sl, tp));
         // #endregion
         ok = trade.Buy(loteOrdem, _Symbol, entrada, sl, tp, "OB Mid Retest BUY " + zona.nome);
      }
   } else if(zona.direcao == -1) {
      executarAgoraNoMid = (MathAbs(tick.bid - zona.mid) <= tol);
      entrada = (UsarOrdemLimitNoMid && !executarAgoraNoMid ? NormalizarPreco(zona.mid) : (tick.bid > 0 ? tick.bid : tick.last));
      if(!UsarOrdemLimitNoMid && MathAbs(entrada - zona.mid) > tol) {
         if(LogDetalhado) {
            PrintFormat("OB EA: execucao ignorada fora do mid | Zona=%s | bid=%.2f | mid=%.2f | tol=%.2f",
                        zona.nome, entrada, zona.mid, tol);
         }
         return false;
      }
      if(!ResolveOpsLots(ORDER_TYPE_SELL, entrada, loteOrdem, expectedTpMoney, expectedSlMoney)) {
         ultimaFalhaSemMargem = true;
         Print("OB EA: falha ao calcular lote SG/SELL na zona ", zona.nome);
         return false;
      }
      if(AjustarLotePorMargem) loteOrdem = CalcularLoteAjustadoPorMargem(ORDER_TYPE_SELL, entrada, loteOrdem);
      else loteOrdem = NormalizarVolume(loteOrdem);
      if(loteOrdem <= 0) {
         ultimaFalhaSemMargem = true;
         Print("OB EA: sem margem para SELL na zona ", zona.nome, " com o lote minimo do ativo.");
         return false;
      }
      sl = NormalizarPreco(entrada + distLoss);
      tp = NormalizarPreco(entrada - distGain);
      if(UsarOrdemLimitNoMid && !executarAgoraNoMid) {
         if(tick.bid >= entrada) {
            if(LogDetalhado) {
               PrintFormat("OB EA: SELL_LIMIT ignorada porque preco ja esta no/acima do mid | Zona=%s | bid=%.2f | mid=%.2f",
                           zona.nome, tick.bid, entrada);
            }
            return false;
         }
         // #region debug-point C:send-sell-limit
         DebugReport("C", "ea_orderblock_retorno.mq5:EnviarOrdemZona", "enviar-sell-limit", StringFormat("{\"zona\":\"%s\",\"entry\":%.5f,\"bid\":%.5f,\"mid\":%.5f,\"sl\":%.5f,\"tp\":%.5f}", DebugEscape(zona.nome), entrada, tick.bid, zona.mid, sl, tp));
         // #endregion
         ok = trade.SellLimit(loteOrdem, entrada, _Symbol, sl, tp, ORDER_TIME_GTC, 0, "OB Mid Retest SELL " + zona.nome);
      } else {
         // #region debug-point C:send-sell-market
         DebugReport("C", "ea_orderblock_retorno.mq5:EnviarOrdemZona", "enviar-sell-market", StringFormat("{\"zona\":\"%s\",\"entry\":%.5f,\"bid\":%.5f,\"mid\":%.5f,\"sl\":%.5f,\"tp\":%.5f}", DebugEscape(zona.nome), entrada, tick.bid, zona.mid, sl, tp));
         // #endregion
         ok = trade.Sell(loteOrdem, _Symbol, entrada, sl, tp, "OB Mid Retest SELL " + zona.nome);
      }
   }

   if(!ok) {
      // #region debug-point D:send-failed
      DebugReport("D", "ea_orderblock_retorno.mq5:EnviarOrdemZona", "ordem-falhou", StringFormat("{\"zona\":\"%s\",\"retcode\":%d,\"descricao\":\"%s\",\"entry\":%.5f,\"mid\":%.5f}", DebugEscape(zona.nome), trade.ResultRetcode(), DebugEscape(trade.ResultRetcodeDescription()), entrada, zona.mid));
      // #endregion
      if(trade.ResultRetcode() == TRADE_RETCODE_NO_MONEY) {
         ultimaFalhaSemMargem = true;
      }
      Print("OB EA ERRO ORDEM: ", trade.ResultRetcode(), " - ", trade.ResultRetcodeDescription(), " | Zona: ", zona.nome);
      return false;
   }

   if(OpsMgmtEnabled()) {
      SetOpsMgmtPendingEntry(expectedSlMoney, expectedTpMoney, loteOrdem, g_opsMgmtLevel, g_opsMgmtHand);
   }

   // #region debug-point D:send-ok
   DebugReport("D", "ea_orderblock_retorno.mq5:EnviarOrdemZona", "ordem-enviada", StringFormat("{\"zona\":\"%s\",\"tipo\":\"%s\",\"entry\":%.5f,\"mid\":%.5f,\"lote\":%.2f}", DebugEscape(zona.nome), (zona.direcao == 1 ? (UsarOrdemLimitNoMid && !executarAgoraNoMid ? "BUY_LIMIT" : "BUY") : (UsarOrdemLimitNoMid && !executarAgoraNoMid ? "SELL_LIMIT" : "SELL")), entrada, zona.mid, loteOrdem));
   // #endregion

   if(AjustarLotePorMargem && MathAbs(loteOrdem - NormalizarVolume(Lote)) > 1e-8) {
      PrintFormat("OB EA AJUSTE LOTE: alvo=%.2f | executado=%.2f | Zona=%s",
                  NormalizarVolume(Lote),
                  loteOrdem,
                  zona.nome);
   }

   PrintFormat("OB EA ORDEM: %s | Zona=%s | Lote=%.2f | Entry=%.2f | Mid=%.2f | Low=%.2f | High=%.2f | SG=%s",
               (zona.direcao == 1
                  ? (UsarOrdemLimitNoMid && !executarAgoraNoMid ? "BUY_LIMIT" : "BUY")
                  : (UsarOrdemLimitNoMid && !executarAgoraNoMid ? "SELL_LIMIT" : "SELL")),
               zona.nome,
               loteOrdem,
               entrada,
               zona.mid,
               zona.low,
               zona.high,
               OpsMgmtStatusText());
   AtualizarComentarioSg();
   return true;
}

string ToLowerText(string value)
{
   string text = value;
   StringToLower(text);
   return(text);
}

bool OpsMgmtEnabled()
{
   return(InpEnableOpsSorosGale);
}

bool OpsMgmtCycleAtivo()
{
   if(!OpsMgmtEnabled()) return(false);
   return(g_opsMgmtNextRiskMoney > 0.0 || g_opsMgmtHand > 1 || g_opsMgmtLevel > 1 || g_opsMgmtPendingEntry);
}

int OpsMgmtMaxLevels()
{
   return(MathMax(1, InpOpsSorosGaleLevels));
}

void ResetOpsMgmtCycle()
{
   g_opsMgmtLevel = 1;
   g_opsMgmtHand = 1;
   g_opsMgmtCycleHadLoss = false;
   g_opsMgmtLossSumMoney = 0.0;
   g_opsMgmtNextRiskMoney = 0.0;
   g_opsMgmtNextLots = 0.0;
   g_opsMgmtPendingEntry = false;
   g_opsMgmtPendingStakeMoney = 0.0;
   g_opsMgmtPendingProfitMoney = 0.0;
   g_opsMgmtPendingLots = 0.0;
   g_opsMgmtPendingLevel = 1;
   g_opsMgmtPendingHand = 1;
}

void EnsureOpsMgmtLevelCountsSize()
{
   int desired = MathMax(1, OpsMgmtMaxLevels());
   int current = ArraySize(g_opsMgmtLevelCounts);
   if(current >= desired) return;
   ArrayResize(g_opsMgmtLevelCounts, desired);
   for(int i = current; i < desired; i++)
      g_opsMgmtLevelCounts[i] = 0;
}

void RegisterOpsMgmtLevelCount(int displayLevel)
{
   if(!OpsMgmtEnabled()) return;
   if(InpOpsSgMode != OB_SG_WITH_LEVELS && InpOpsSgMode != OB_SG_FULL_RECOVERY)
      return;
   int levelIndex = MathMax(0, displayLevel);
   EnsureOpsMgmtLevelCountsSize();
   if(levelIndex >= ArraySize(g_opsMgmtLevelCounts)) return;
   g_opsMgmtLevelCounts[levelIndex]++;
}

void UpdateOpsMgmtExtremes(int displayLevel, double lots)
{
   if(displayLevel > g_opsMgmtHighestLevel)
      g_opsMgmtHighestLevel = displayLevel;
   if(lots > g_opsMgmtHighestLots)
      g_opsMgmtHighestLots = lots;
}

double OpsNextRecoveryRiskMoney(double totalFailedRisk)
{
   if(InpOpsSingleHandRecovery)
      return(totalFailedRisk);
   return(totalFailedRisk / 2.0);
}

void UpdateOpsMgmtNextLotPreview(double referenceLots, double referenceStakeMoney)
{
   g_opsMgmtNextLots = 0.0;
   if(g_opsMgmtNextRiskMoney <= 0.0 || referenceLots <= 0.0 || referenceStakeMoney <= 0.0)
      return;
   g_opsMgmtNextLots = NormalizarVolume(referenceLots * (g_opsMgmtNextRiskMoney / referenceStakeMoney));
}

void AdvanceOpsMgmtFromClosedTrade(string resultValue, double stakeMoney, double profitMoney, double closedLots)
{
   if(!OpsMgmtEnabled())
   {
      ResetOpsMgmtCycle();
      return;
   }

   string resultNorm = ToLowerText(resultValue);
   stakeMoney = MathMax(0.0, stakeMoney);
   profitMoney = MathMax(0.0, profitMoney);
   closedLots = MathMax(0.0, closedLots);

   if(resultNorm != "win" && resultNorm != "loss")
      return;

   if(resultNorm == "win")
   {
      if(InpOpsSgMode == OB_SG_FULL_RECOVERY
         || InpOpsSingleHandRecovery
         || g_opsMgmtHand >= 2)
      {
         ResetOpsMgmtCycle();
      }
      else
      {
         g_opsMgmtNextRiskMoney = stakeMoney + profitMoney;
         g_opsMgmtHand = 2;
         UpdateOpsMgmtNextLotPreview(closedLots, stakeMoney);
      }
      return;
   }

   // loss
   g_opsMgmtCycleHadLoss = true;
   if(InpOpsSgMode == OB_SG_SOROS_ONLY)
   {
      ResetOpsMgmtCycle();
      return;
   }

   if(InpOpsSgMode == OB_SG_FULL_RECOVERY)
   {
      double totalFailedRisk = g_opsMgmtLossSumMoney + stakeMoney;
      g_opsMgmtLossSumMoney = totalFailedRisk;
      if(g_opsMgmtLevel < OpsMgmtMaxLevels())
      {
         g_opsMgmtLevel++;
         g_opsMgmtHand = 1;
         g_opsMgmtNextRiskMoney = totalFailedRisk;
         UpdateOpsMgmtNextLotPreview(closedLots, stakeMoney);
      }
      else
         ResetOpsMgmtCycle();
      return;
   }

   // WITH_LEVELS
   double levelBaseStake = stakeMoney;
   if(!InpOpsSingleHandRecovery && g_opsMgmtHand >= 2 && profitMoney > 0.0)
   {
      double divisor = 1.0 + (profitMoney / stakeMoney);
      if(divisor < 0.01) divisor = 0.01;
      levelBaseStake = stakeMoney / divisor;
   }
   double totalFailedRisk = g_opsMgmtLossSumMoney + levelBaseStake;
   g_opsMgmtLossSumMoney = totalFailedRisk;
   if(g_opsMgmtLevel < OpsMgmtMaxLevels())
   {
      g_opsMgmtLevel++;
      g_opsMgmtHand = 1;
      g_opsMgmtNextRiskMoney = OpsNextRecoveryRiskMoney(totalFailedRisk);
      UpdateOpsMgmtNextLotPreview(closedLots, stakeMoney);
   }
   else
      ResetOpsMgmtCycle();
}

string SgModeText(ENUM_OB_SG_MODE mode)
{
   if(mode == OB_SG_SOROS_ONLY) return("SOROS_ONLY");
   if(mode == OB_SG_FULL_RECOVERY) return("FULL_RECOVERY");
   return("WITH_LEVELS");
}

string OpsMgmtStatusText()
{
   if(!OpsMgmtEnabled())
      return("OFF");
   string mode = SgModeText(InpOpsSgMode);
   if(g_opsMgmtNextRiskMoney > 0.0)
      return(StringFormat("%s L%d M%d risco=%.2f lote~%.2f",
                          mode,
                          g_opsMgmtLevel,
                          g_opsMgmtHand,
                          g_opsMgmtNextRiskMoney,
                          g_opsMgmtNextLots));
   return(StringFormat("%s L%d M%d base", mode, g_opsMgmtLevel, g_opsMgmtHand));
}

void AtualizarComentarioSg()
{
   if(!InpEnableOpsSorosGale)
   {
      Comment("");
      return;
   }
   Comment(
      "OB OrderBlock + Soros/Gale TP/SL\n",
      "Modo: ", SgModeText(InpOpsSgMode), "\n",
      "Status: ", OpsMgmtStatusText(), "\n",
      "Placar: W=", IntegerToString(g_opsScoreWins),
      " L=", IntegerToString(g_opsScoreLosses),
      " D=", IntegerToString(g_opsScoreDraws), "\n",
      "Maior nivel: ", IntegerToString(g_opsMgmtHighestLevel),
      " | Maior lote: ", DoubleToString(g_opsMgmtHighestLots, 2)
   );
}

double EstimarDinheiroMovimentoPorLote(const ENUM_ORDER_TYPE tipo, const double entrada, const double saida)
{
   double profit = 0.0;
   if(!OrderCalcProfit(tipo, _Symbol, 1.0, entrada, saida, profit))
      return(0.0);
   return(MathAbs(profit));
}

bool ResolveOpsLots(const ENUM_ORDER_TYPE tipo, const double entrada, double &volume, double &expectedTpMoney, double &expectedSlMoney)
{
   expectedTpMoney = 0.0;
   expectedSlMoney = 0.0;
   volume = NormalizarVolume(Lote);

   double distGain = DistanciaPontos(GainPontos);
   double distLoss = DistanciaPontos(LossPontos);
   double tpPrice = (tipo == ORDER_TYPE_BUY || tipo == ORDER_TYPE_BUY_LIMIT)
                    ? (entrada + distGain)
                    : (entrada - distGain);
   double slPrice = (tipo == ORDER_TYPE_BUY || tipo == ORDER_TYPE_BUY_LIMIT)
                    ? (entrada - distLoss)
                    : (entrada + distLoss);

   double tpMoneyPerLot = EstimarDinheiroMovimentoPorLote(tipo, entrada, tpPrice);
   double slMoneyPerLot = EstimarDinheiroMovimentoPorLote(tipo, entrada, slPrice);

   if(!OpsMgmtEnabled() || g_opsMgmtNextRiskMoney <= 0.0)
   {
      expectedTpMoney = tpMoneyPerLot * volume;
      expectedSlMoney = slMoneyPerLot * volume;
      g_opsMgmtNextLots = volume;
      return(volume > 0.0);
   }

   if(InpOpsSgMode == OB_SG_FULL_RECOVERY)
   {
      if(tpMoneyPerLot > 0.0)
         volume = NormalizarVolume(g_opsMgmtNextRiskMoney / tpMoneyPerLot);
   }
   else if(slMoneyPerLot > 0.0)
   {
      volume = NormalizarVolume(g_opsMgmtNextRiskMoney / slMoneyPerLot);
   }

   if(volume <= 0.0)
      volume = NormalizarVolume(Lote);

   expectedTpMoney = tpMoneyPerLot * volume;
   expectedSlMoney = slMoneyPerLot * volume;
   g_opsMgmtNextLots = volume;

   if(LogDetalhado)
   {
      PrintFormat("OB EA SG LOTE: modo=%s riscoAlvo=%.2f volume=%.2f tp/lote=%.2f sl/lote=%.2f",
                  SgModeText(InpOpsSgMode),
                  g_opsMgmtNextRiskMoney,
                  volume,
                  tpMoneyPerLot,
                  slMoneyPerLot);
   }
   return(volume > 0.0);
}

void SetOpsMgmtPendingEntry(double stakeMoney, double profitMoney, double lots, int level, int hand)
{
   g_opsMgmtPendingEntry = true;
   g_opsMgmtPendingStakeMoney = MathMax(0.0, stakeMoney);
   g_opsMgmtPendingProfitMoney = MathMax(0.0, profitMoney);
   g_opsMgmtPendingLots = MathMax(0.0, lots);
   g_opsMgmtPendingLevel = MathMax(1, level);
   g_opsMgmtPendingHand = MathMax(1, hand);
   UpdateOpsMgmtExtremes(MathMax(0, level - 1), lots);
}

void RegisterOpsMgmtTrackedPosition(ulong positionId)
{
   if(positionId == 0 || !OpsMgmtEnabled() || !g_opsMgmtPendingEntry) return;
   int count = ArraySize(g_opsMgmtPositionIds);
   ArrayResize(g_opsMgmtPositionIds, count + 1);
   ArrayResize(g_opsMgmtPositionStakeMoney, count + 1);
   ArrayResize(g_opsMgmtPositionProfitMoney, count + 1);
   ArrayResize(g_opsMgmtPositionLots, count + 1);
   ArrayResize(g_opsMgmtPositionLevels, count + 1);
   ArrayResize(g_opsMgmtPositionHands, count + 1);
   g_opsMgmtPositionIds[count] = positionId;
   g_opsMgmtPositionStakeMoney[count] = g_opsMgmtPendingStakeMoney;
   g_opsMgmtPositionProfitMoney[count] = g_opsMgmtPendingProfitMoney;
   g_opsMgmtPositionLots[count] = g_opsMgmtPendingLots;
   g_opsMgmtPositionLevels[count] = g_opsMgmtPendingLevel;
   g_opsMgmtPositionHands[count] = g_opsMgmtPendingHand;
   g_opsMgmtPendingEntry = false;
}

bool ConsumeOpsMgmtTrackedPosition(ulong positionId, double &stakeMoney, double &profitMoney, double &lots, int &level, int &hand)
{
   stakeMoney = 0.0; profitMoney = 0.0; lots = 0.0; level = 1; hand = 1;
   if(positionId == 0) return(false);
   int count = ArraySize(g_opsMgmtPositionIds);
   for(int i = 0; i < count; i++)
   {
      if(g_opsMgmtPositionIds[i] != positionId) continue;
      stakeMoney = g_opsMgmtPositionStakeMoney[i];
      profitMoney = g_opsMgmtPositionProfitMoney[i];
      lots = g_opsMgmtPositionLots[i];
      level = g_opsMgmtPositionLevels[i];
      hand = g_opsMgmtPositionHands[i];
      for(int j = i; j < count - 1; j++)
      {
         g_opsMgmtPositionIds[j] = g_opsMgmtPositionIds[j + 1];
         g_opsMgmtPositionStakeMoney[j] = g_opsMgmtPositionStakeMoney[j + 1];
         g_opsMgmtPositionProfitMoney[j] = g_opsMgmtPositionProfitMoney[j + 1];
         g_opsMgmtPositionLots[j] = g_opsMgmtPositionLots[j + 1];
         g_opsMgmtPositionLevels[j] = g_opsMgmtPositionLevels[j + 1];
         g_opsMgmtPositionHands[j] = g_opsMgmtPositionHands[j + 1];
      }
      ArrayResize(g_opsMgmtPositionIds, count - 1);
      ArrayResize(g_opsMgmtPositionStakeMoney, count - 1);
      ArrayResize(g_opsMgmtPositionProfitMoney, count - 1);
      ArrayResize(g_opsMgmtPositionLots, count - 1);
      ArrayResize(g_opsMgmtPositionLevels, count - 1);
      ArrayResize(g_opsMgmtPositionHands, count - 1);
      return(true);
   }
   return(false);
}

void TrackOpsTpPosition(ulong positionId)
{
   if(positionId == 0) return;
   int count = ArraySize(g_opsTpPositionIds);
   for(int i = 0; i < count; i++)
      if(g_opsTpPositionIds[i] == positionId) return;
   ArrayResize(g_opsTpPositionIds, count + 1);
   g_opsTpPositionIds[count] = positionId;
}

bool ConsumeTrackedOpsTpPosition(ulong positionId)
{
   int count = ArraySize(g_opsTpPositionIds);
   for(int i = 0; i < count; i++)
   {
      if(g_opsTpPositionIds[i] != positionId) continue;
      for(int j = i; j < count - 1; j++)
         g_opsTpPositionIds[j] = g_opsTpPositionIds[j + 1];
      ArrayResize(g_opsTpPositionIds, count - 1);
      return(true);
   }
   return(false);
}
