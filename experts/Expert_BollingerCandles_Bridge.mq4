#property copyright "Copyright 2026, GC Softwares"
#property link      "https://gcsoftwares.com"
#property version   "1.03"
#property strict

enum ENUM_BB_SIGNAL_MODE
{
   BB_SIGNAL_TOUCH_ONLY = 0,
   BB_SIGNAL_TOUCH_RSI = 1,
   BB_SIGNAL_TOUCH_PATTERN = 2,
   BB_SIGNAL_TOUCH_RSI_PATTERN = 3
};

enum ENUM_BB_FILTER_PRESET
{
   BB_FILTER_PRESET_M15 = 0,
   BB_FILTER_PRESET_M5 = 1
};

enum ENUM_BB_SKIP_LOSS_MODE
{
   BB_SKIP_MODE_DISABLED = 0,
   BB_SKIP_MODE_WAIT_1_LOSS = 1,
   BB_SKIP_MODE_WAIT_2_LOSSES = 2
};

#define BB_EVENT_FORCE_SCORE_REFRESH 1
#define BB_EVENT_FORCE_CONFIG_REFRESH 2
#define BB_PATTERN_SCORE_COUNT 13
#define BB_SKIP_WAIT_LOSS 0
#define BB_SKIP_SEND_NEXT 1

input group "Conexao e Painel"
input string InpUrlApi = "https://gcsoftwares.com/api/signals"; // URL da API | Endereco para envio dos sinais ao painel
input string InpTokenBearer = "wcClv0vHJmGSXTuDBJOAJXMj7EKg0lDP9kVwKzu9KUAGp4o3IyjBGhXjWgGG66oC"; // Token Bearer | Chave de autenticacao da API
input string InpIdRobo = "demo"; // ID do robo | Identificador deste robo no painel
input string InpFonteSinal = "bollinger"; // Fonte do sinal | Nome da estrategia enviado ao painel
input bool InpLogsDetalhados = true; // Logs detalhados | Mostra eventos e acoes no Diario
input bool InpLogsVerbosos = true; // Logs verbosos | Mostra detalhes extras dos sinais
input bool InpEnviarResultadoGaleVirtual = true; // Resultado gale virtual | Apos LOSS, avalia a proxima vela como Gale 1 e envia ao painel

input group "Entrada Inteligente"
input bool InpEntradaInteligente = true; // Entrada inteligente | Envia ARM, aguarda taxa melhor no MT4 e so entao envia EXECUTE ao Copy Trader
input double InpEntradaInteligentePips = 2.0; // Offset em pips | PUT aguarda subir | CALL aguarda cair em relacao a abertura da vela
input int InpEntradaInteligenteMaxWaitSeg = 0; // Tempo maximo de espera (s) | 0 = ate o fim da vela atual

input group "Alertas"
input bool InpAlertaPopup = true; // Alerta pop-up | Mostra aviso na tela do terminal
input bool InpAlertaSonoro = true; // Alerta sonoro | Toca um som quando surgir sinal
input string InpArquivoSom = "alert.wav"; // Arquivo de som | Nome do arquivo WAV do alerta

input group "Interface e Painel"
input bool InpExibirUiGrafico = true; // Exibir painel no grafico | Mostra botoes, status e controles
input bool InpModoPainelMestre = false; // Modo painel mestre | Um grafico controla a UI completa e os outros mostram placar
input bool InpEsteGraficoPainelMestre = false; // Este grafico e o painel mestre | Usa este grafico como painel principal
input bool InpAplicarTemplateAoAnexar = true; // Aplicar template ao anexar | Carrega um template automatico no grafico
input string InpNomeTemplateAoAnexar = "Bollinger_rsi.tpl"; // Nome do template ao anexar | Arquivo TPL carregado automaticamente
input int InpUiCanto = 0; // Canto do painel | 0 sup. esq. | 1 sup. dir. | 2 inf. esq. | 3 inf. dir.
input int InpUiPosicaoX = 10; // Posicao X do painel | Distancia horizontal a partir do canto
input int InpUiPosicaoY = 20; // Posicao Y do painel | Distancia vertical a partir do canto
input int InpUiLarguraBotao = 150; // Largura base dos botoes | Tamanho horizontal do painel
input int InpUiAlturaBotao = 22; // Altura base dos botoes | Tamanho vertical do painel
input bool InpExibirPlacares = true; // Exibir placares | Mostra placar do ativo e placar geral

input group "Bandas de Bollinger e Visual"
input int InpPeriodoBandas = 20; // Periodo das bandas | Quantidade de candles usada no calculo da Bollinger
input double InpDesvioBandas = 2.0; // Desvio das bandas | Largura das bandas: maior = mais abertas
input int InpDeslocamentoBandas = 0; // Deslocamento das bandas | Move o desenho das bandas para frente ou para tras
input ENUM_APPLIED_PRICE InpPrecoAplicadoBandas = PRICE_CLOSE; // Preco aplicado nas bandas | Preco usado no calculo da Bollinger
input bool InpDesenharBandas = true; // Desenhar bandas no grafico | Mostra as linhas da Bollinger
input int InpCandlesDesenharBandas = 800; // Quantidade de candles desenhados | Historico visual das bandas
input color InpCorBandaSuperior = clrTomato; // Cor da banda superior | Linha de sobrecompra visual
input color InpCorBandaCentral = clrSilver; // Cor da banda central | Linha media da Bollinger
input color InpCorBandaInferior = clrDeepSkyBlue; // Cor da banda inferior | Linha de sobrevenda visual
input int InpEspessuraBandas = 1; // Espessura das bandas | Largura das linhas da Bollinger
input bool InpDesenharLinhasEmaFiltro = true; // Desenhar linha da EMA | Mostra a EMA do filtro no grafico
input color InpCorEmaLenta = clrWhite; // Cor da EMA lenta | Linha visual do filtro de tendencia
input int InpEspessuraEmaFiltro = 1; // Espessura da EMA | Largura da linha do filtro
input bool InpDesenharSetasSinal = true; // Desenhar setas dos sinais | Marca entradas confirmadas no grafico
input color InpCorSetaCompra = clrLime; // Cor da seta de compra | Cor visual do sinal CALL
input color InpCorSetaVenda = clrRed; // Cor da seta de venda | Cor visual do sinal PUT
input int InpCodigoSetaCall = 233; // Codigo da seta de compra | Codigo Wingdings do CALL
input int InpCodigoSetaPut = 234; // Codigo da seta de venda | Codigo Wingdings do PUT
input int InpOffsetSetaPontos = 12; // Distancia da seta | Espaco em pontos em relacao ao candle
input bool InpDesenharLabelPadrao = true; // Mostrar nome do padrao | Escreve o padrao no grafico
input int InpOffsetLabelPadraoPontos = 22; // Distancia do nome do padrao | Espaco em pontos em relacao ao candle
input bool InpDesenharMarcadoresToque = true; // Desenhar marcadores de toque | Marca onde houve toque na banda
input color InpCorToqueInferior = clrAqua; // Cor do toque na banda inferior | Marcador visual de compra
input color InpCorToqueSuperior = clrOrangeRed; // Cor do toque na banda superior | Marcador visual de venda
input int InpCodigoToqueInferior = 159; // Codigo do marcador inferior | Codigo Wingdings do toque na banda baixa
input int InpCodigoToqueSuperior = 159; // Codigo do marcador superior | Codigo Wingdings do toque na banda alta
input int InpOffsetMarcadorToquePontos = 6; // Distancia do marcador de toque | Espaco em pontos em relacao ao candle
input bool InpBackfillAoIniciar = true; // Reconstruir historico ao iniciar | Redesenha sinais antigos no grafico
input int InpCandlesBackfill = 3800; // Quantidade de candles do historico | Limite do backfill visual

input group "Sinais e Filtros"
input ENUM_BB_SIGNAL_MODE InpModoSinal = BB_SIGNAL_TOUCH_RSI_PATTERN; // Modo de entrada | Toque | Toque + RSI | Toque + Padrao | Toque + RSI + Padrao
input int InpToleranciaProximidadeBandaPontos = 8; // Tolerancia de proximidade da banda | Aceita quase toque sem encostar exato, em pontos
input int InpPenetracaoMinimaBandaPontos = 2; // Penetracao minima na banda | Exige invasao real da banda antes do sinal, em pontos
input bool InpExigirFechamentoDentroBanda = true; // Exigir fechamento dentro da banda | So valida se o candle fechar do lado interno
input int InpMemoriaToqueCandles = 2; // Memoria do toque | Quantos candles ainda podem aproveitar o ultimo toque
input bool InpAtivarCooldownEntreSinais = true; // Cooldown entre sinais | Evita sinais muito proximos no mesmo ativo
input int InpMinutosEntreSinaisMesmoAtivo = 20; // Tempo minimo entre sinais do mesmo ativo | Espera em minutos
input bool InpUsarFiltroRsi = true; // Usar filtro RSI | So libera compra na sobrevenda e venda na sobrecompra
input int InpPeriodoRsi = 19; // Periodo do RSI | Quantidade de candles usada no calculo do RSI
input double InpRsiSobrevendido = 28.0; // RSI de sobrevenda | Abaixo deste valor libera compras
input double InpRsiSobrecomprado = 72.0; // RSI de sobrecompra | Acima deste valor libera vendas
input bool InpUsarFiltroEma = true; // Usar filtro EMA de tendencia | Filtra entradas contra a direcao da tendencia
input int InpPeriodoEmaLenta = 50; // Periodo da EMA lenta | EMA principal da tendencia
input int InpLookbackTendencia = 40; // Candles para medir a inclinacao da tendencia | Lookback do filtro EMA

input group "Padroes Candlestick"
input bool InpAtivarEngolfoAlta = true; // Usar Engolfo de Alta | Ativa este padrao de reversao compradora
input bool InpAtivarEngolfoBaixa = true; // Usar Engolfo de Baixa | Ativa este padrao de reversao vendedora
input bool InpAtivarHaramiAlta = false; // Usar Harami de Alta | Ativa este padrao de reversao compradora
input bool InpAtivarHaramiBaixa = false; // Usar Harami de Baixa | Ativa este padrao de reversao vendedora
input bool InpAtivarMartelo = true; // Usar Martelo | Ativa este padrao de reversao compradora
input bool InpAtivarEstrelaCadente = true; // Usar Estrela Cadente | Ativa este padrao de reversao vendedora
input bool InpAtivarDoji = false; // Usar Doji | Ativa leitura de indecisao como padrao
input bool InpAtivarLinhaPerfurante = true; // Usar Linha Perfurante | Ativa este padrao comprador
input bool InpAtivarNuvemNegra = true; // Usar Nuvem Negra | Ativa este padrao vendedor
input bool InpAtivarEstrelaManha = true; // Usar Estrela da Manha | Ativa este padrao comprador
input bool InpAtivarEstrelaNoite = true; // Usar Estrela da Noite | Ativa este padrao vendedor
input double InpCorpoMinimoPontos = 8.0; // Corpo minimo do candle | Tamanho minimo em pontos para considerar o padrao
input double InpCorpoMaximoDojiPontos = 3.0; // Corpo maximo do Doji | Limite em pontos para classificar como doji
input double InpRelacaoSombraMartelo = 2.0; // Relacao minima da sombra do martelo | Tamanho da cauda em relacao ao corpo
input double InpPavioOpostoMaxCorpo = 0.7; // Pavio oposto maximo | Percentual do corpo aceito em martelo e estrela

input group "Aberturas de sessao Forex"
input bool InpBloquearAberturaSessao = true; // Bloquear aberturas de sessao | Nao envia sinais na janela de abertura (GMT)
input int InpJanelaAposAberturaMin = 60; // Minutos apos a abertura | Janela de bloqueio depois do horario (padrao 60)
input int InpJanelaAntesAberturaMin = 0; // Minutos antes da abertura | 0 = so depois da abertura
input int InpAjusteGmtHoras = 0; // Ajuste GMT (horas) | Use +1/-1 se o horario da sua corretora/DST estiver deslocado
input bool InpBloquearAsia = true; // Asia / Toquio | Bloqueia 00:00 GMT
input bool InpBloquearLondres = true; // Londres | Bloqueia 08:00 GMT
input bool InpBloquearNovaYork = true; // Nova York | Bloqueia 13:00 GMT
input bool InpBloquearSydney = true; // Sydney / abertura semanal | Bloqueia 22:00 GMT
input string InpHorariosExtrasGmt = ""; // Horarios extras GMT | Ex.: 07:00,14:30 (separados por virgula)

input group "Ciclo e Pre-Close"
input int InpToleranciaResultadoPontos = 0; // Tolerancia do resultado | Margem em pontos para considerar empate (draw)
input int InpPreCloseSegundos = 5; // Pre-close | Segundos antes do fechamento da vela para antecipar o sinal
input bool InpConfirmarCorProximaVela = true; // Confirmar pela cor da proxima vela | So envia se a vela seguinte fechar a favor
input bool InpInvertSignalDirection = false; // Inverter sinal | Onde for compra gera venda e onde for venda gera compra
input ENUM_BB_SKIP_LOSS_MODE InpModoSkipLoss = BB_SKIP_MODE_WAIT_1_LOSS; // Modo skip loss | Desativado | Pular 1 loss | Pular 2 losses seguidos
input bool InpSalvarRelatorioBacktestTxt = true; // Salvar relatorio no backtest | Gera TXT com wins/losses por data e por ano no tester/files
input bool InpBloquearSequenciaLoss = true; // Bloquear apos sequencia de losses | Pausa sinais depois de varias perdas
input int InpQtdLossesBloqueio = 2; // Quantidade de losses para bloquear | Limite da sequencia de perdas
input int InpQtdSinaisBloquear = 3; // Quantidade de sinais a bloquear | Proximos sinais ignorados apos o limite

input group "Scalper"
input bool InpAtivarScalper = false; // Ativar modo scalper | Permite abrir ordens reais pelo EA
input double InpLoteScalper = 0.01; // Lote base do scalper | Tamanho inicial das ordens
input int InpTakeProfitScalperPontos = 3800; // Take profit do scalper | Alvo em pontos
input int InpStopLossScalperPontos = 400; // Stop loss do scalper | Risco em pontos

datetime g_lastClosedBarTime = 0;
datetime g_lastTriggeredSignalBarTime = 0;
bool     g_lowerTouchActive = false;
bool     g_upperTouchActive = false;
int      g_lowerTouchBarsLeft = 0;
int      g_upperTouchBarsLeft = 0;
double   g_lowerTouchBandPrice = 0.0;
double   g_upperTouchBandPrice = 0.0;
datetime g_lowerTouchBarTime = 0;
datetime g_upperTouchBarTime = 0;

bool     g_pendingActive = false;
bool     g_pendingIsCall = false;
double   g_pendingEntryPrice = 0.0;
datetime g_pendingEntryBarTime = 0;
datetime g_pendingSignalTs = 0;
string   g_pendingSignalKey = "";
string   g_pendingSignalTf = "";
string   g_pendingFonte = "";
string   g_pendingPattern = "";
bool     g_pendingUseEntryBarOpen = false;

bool     g_smartEntryActive = false;
bool     g_smartEntryIsCall = false;
double   g_smartEntryCandleOpen = 0.0;
double   g_smartEntryTargetPrice = 0.0;
datetime g_smartEntryDeadline = 0;
datetime g_smartEntrySignalTs = 0;
string   g_smartEntrySignalKey = "";
string   g_smartEntryTf = "";
string   g_smartEntryFonte = "";
string   g_smartEntryPattern = "";
double   g_smartEntryBandPrice = 0.0;
string   g_smartEntryLevelId = "";
datetime g_smartEntryTouchBarTime = 0;
datetime g_smartEntrySignalBarTime = 0;
datetime g_smartEntryPendingEntryBarTime = 0;
bool     g_smartEntryPendingUseEntryBarOpen = false;
double   g_smartEntryAnchorPrice = 0.0;
bool     g_smartEntryDrawVisuals = false;

// Gale virtual 1: apos LOSS da entrada, avalia a proxima vela e reporta ao painel.
bool     g_galePendingActive = false;
bool     g_galePendingIsCall = false;
double   g_galePendingEntryPrice = 0.0;
datetime g_galePendingEntryBarTime = 0;
datetime g_galePendingSignalTs = 0;
string   g_galePendingSignalKey = "";
string   g_galePendingSignalTf = "";
string   g_galePendingFonte = "";
int      g_galePendingLevel = 1;
int      g_consecutiveLosses = 0;
int      g_blockRemainingSignals = 0;
ENUM_BB_SIGNAL_MODE g_signalModeCurrent = BB_SIGNAL_TOUCH_RSI_PATTERN;
bool     g_enableBullishEngulfing = true;
bool     g_enableBearishEngulfing = true;
bool     g_enableHaramiAlta = false;
bool     g_enableHaramiBaixa = false;
bool     g_enableHammer = true;
bool     g_enableShootingStar = true;
bool     g_enableDoji = false;
bool     g_enablePiercingLine = true;
bool     g_enableDarkCloudCover = true;
bool     g_enableMorningStar = true;
bool     g_enableEveningStar = true;
bool     g_useEmaTrendFilter = true;
int      g_scoreWins = 0;
int      g_scoreLosses = 0;
int      g_scoreDraws = 0;
int      g_scoreSignals = 0;
string   g_backtestDateKeys[];
int      g_backtestDateWins[];
int      g_backtestDateLosses[];
int      g_backtestDateDraws[];
string   g_backtestYearKeys[];
int      g_backtestYearWins[];
int      g_backtestYearLosses[];
int      g_backtestYearDraws[];
datetime g_backtestFirstResultTs = 0;
datetime g_backtestLastResultTs = 0;
int      g_emaSlowPeriodCurrent = 50;
int      g_trendSlopeLookbackCurrent = 30;
ENUM_BB_FILTER_PRESET g_filterPresetCurrent = BB_FILTER_PRESET_M5;
double   g_rsiOversoldCurrent = 28.0;
double   g_rsiOverboughtCurrent = 72.0;
int      g_rsiPeriodCurrent = 19;
int      g_rsiPeriodM15Current = 19;
double   g_rsiOversoldM15Current = 28.0;
double   g_rsiOverboughtM15Current = 72.0;
int      g_rsiPeriodM5Current = 19;
double   g_rsiOversoldM5Current = 28.0;
double   g_rsiOverboughtM5Current = 72.0;
int      g_bandNearToleranceCurrent = 8;
int      g_bandMinPenetrationCurrent = 2;
int      g_bandNearToleranceM15Current = 8;
int      g_bandMinPenetrationM15Current = 2;
int      g_bandNearToleranceM5Current = 8;
int      g_bandMinPenetrationM5Current = 2;
bool     g_skipUntilLossEnabled = true;
bool     g_invertSignalDirection = false;
int      g_skipUntilLossMode = BB_SKIP_MODE_WAIT_1_LOSS;
bool     g_skipPendingActive = false;
bool     g_skipPendingSent = false;
bool     g_skipPendingIsCall = false;
double   g_skipPendingEntryPrice = 0.0;
datetime g_skipPendingEntryBarTime = 0;
datetime g_skipPendingSignalTs = 0;
string   g_skipPendingSignalKey = "";
string   g_skipPendingSignalTf = "";
string   g_skipPendingFonte = "";
string   g_skipPendingPattern = "";
string   g_skipLastResult = "";
string   g_skipLastSymbol = "";
bool     g_skipLastSent = false;
bool     g_preCloseEnabled = true;
bool     g_smartEntryEnabled = true;
double   g_smartEntryOffsetPips = 2.0;
bool     g_enableSignalCooldown = true;
bool     g_nextCandleColorConfirmEnabled = false;
bool     g_requireCloseInsideBand = true;
bool     g_nextCandleColorPendingActive = false;
bool     g_nextCandleColorPendingIsCall = false;
double   g_nextCandleColorPendingBandPrice = 0.0;
datetime g_nextCandleColorPendingTouchBarTime = 0;
string   g_nextCandleColorPendingPattern = "";
datetime g_nextCandleColorPendingPatternBarTime = 0;
double   g_nextCandleColorPendingPatternAnchorPrice = 0.0;
int      g_patternWins[BB_PATTERN_SCORE_COUNT];
int      g_patternLosses[BB_PATTERN_SCORE_COUNT];
int      g_patternDraws[BB_PATTERN_SCORE_COUNT];
int      g_patternSignals[BB_PATTERN_SCORE_COUNT];

bool _UseMasterUiMode()
{
   return(InpModoPainelMestre);
}

string _SharedMasterUiChartKey()
{
   return("BB_CFG_MASTER_UI_CHART_MQ4");
}

bool _ChartIdIsOpen(long chartId)
{
   if(chartId <= 0)
      return(false);

   long current = ChartFirst();
   while(current >= 0)
   {
      if(current == chartId)
         return(true);
      current = ChartNext(current);
   }
   return(false);
}

long _CurrentMasterUiChartId()
{
   string key = _SharedMasterUiChartKey();
   if(!GlobalVariableCheck(key))
      return(0);

   long chartId = (long)MathRound(GlobalVariableGet(key));
   if(chartId > 0 && !_ChartIdIsOpen(chartId))
   {
      GlobalVariableSet(key, 0.0);
      return(0);
   }
   return(chartId);
}

void _EnsureMasterUiChartRegistration()
{
   if(!_UseMasterUiMode())
      return;

   string key = _SharedMasterUiChartKey();
   if(InpEsteGraficoPainelMestre)
   {
      if(_CurrentMasterUiChartId() != ChartID())
         GlobalVariableSet(key, (double)ChartID());
   }
   else if(!GlobalVariableCheck(key))
      GlobalVariableSet(key, 0.0);
}

bool _ThisChartIsMasterUi()
{
   if(!_UseMasterUiMode())
      return(true);
   if(InpEsteGraficoPainelMestre)
      return(true);

   long masterChartId = _CurrentMasterUiChartId();
   if(masterChartId <= 0)
      return(false);
   return(masterChartId == ChartID());
}

bool _ShouldShowFullChartUi()
{
   return(InpExibirUiGrafico && _ThisChartIsMasterUi());
}

bool _ShouldShowLocalOnlyScoreUi()
{
   return(InpExibirPlacares && _UseMasterUiMode() && !_ThisChartIsMasterUi());
}

string _TemplateAutoApplyKey()
{
   return("BB_TEMPLATE_AUTO_" + _Symbol + "_" + IntegerToString(_Period) + "_" + IntegerToString((int)ChartID()));
}

string _NormalizedTemplateName()
{
   string templateName = InpNomeTemplateAoAnexar;
   StringTrimLeft(templateName);
   StringTrimRight(templateName);
   if(StringLen(templateName) <= 0)
      return("");

   if(StringLen(templateName) < 4)
      return(templateName + ".tpl");

   string suffix = StringSubstr(templateName, StringLen(templateName) - 4);
   if(suffix != ".tpl" && suffix != ".TPL")
      templateName += ".tpl";
   return(templateName);
}

bool _TryApplyStartupTemplate()
{
   if(!InpAplicarTemplateAoAnexar)
      return(false);

   string templateName = _NormalizedTemplateName();
   if(StringLen(templateName) <= 0)
      return(false);

   string flagKey = _TemplateAutoApplyKey();
   if(GlobalVariableCheck(flagKey))
   {
      GlobalVariableDel(flagKey);
      return(false);
   }

   GlobalVariableSet(flagKey, (double)(TimeCurrent() > 0 ? TimeCurrent() : GetTickCount()));
   ResetLastError();
   if(!ChartApplyTemplate(0, templateName))
   {
      int err = GetLastError();
      GlobalVariableDel(flagKey);
      if(InpLogsDetalhados)
         Print("Falha ao aplicar template automatico: ", templateName, " | erro=", IntegerToString(err));
      return(false);
   }

   if(InpLogsDetalhados)
      Print("Aplicando template automatico: ", templateName);
   return(true);
}

int OnInit()
{
   if(_TryApplyStartupTemplate())
      return(INIT_SUCCEEDED);
   _EnsureMasterUiChartRegistration();
   _CurrentGlobalScoreRevision();
   g_signalModeCurrent = InpModoSinal;
   _LoadPatternTogglesFromInputs();
   g_useEmaTrendFilter = InpUsarFiltroEma;
   g_invertSignalDirection = InpInvertSignalDirection;
    g_emaSlowPeriodCurrent = MathMax(2, InpPeriodoEmaLenta);
   g_trendSlopeLookbackCurrent = MathMax(1, InpLookbackTendencia);
   g_rsiPeriodM15Current = MathMax(2, InpPeriodoRsi);
   g_rsiOversoldM15Current = InpRsiSobrevendido;
   g_rsiOverboughtM15Current = InpRsiSobrecomprado;
   g_rsiPeriodM5Current = MathMax(2, InpPeriodoRsi);
   g_rsiOversoldM5Current = InpRsiSobrevendido;
   g_rsiOverboughtM5Current = InpRsiSobrecomprado;
   g_bandNearToleranceM15Current = InpToleranciaProximidadeBandaPontos;
   g_bandMinPenetrationM15Current = InpPenetracaoMinimaBandaPontos;
   g_bandNearToleranceM5Current = InpToleranciaProximidadeBandaPontos;
   g_bandMinPenetrationM5Current = InpPenetracaoMinimaBandaPontos;
   g_skipUntilLossMode = _NormalizeSkipLossMode((int)InpModoSkipLoss);
   g_skipUntilLossEnabled = _IsSkipLossEnabled();
   // Com confirmacao da proxima vela, entrada antecipada fica OFF por padrao.
   g_preCloseEnabled = !InpConfirmarCorProximaVela;
   g_smartEntryEnabled = InpEntradaInteligente;
   g_smartEntryOffsetPips = MathMax(0.0, InpEntradaInteligentePips);
   g_enableSignalCooldown = InpAtivarCooldownEntreSinais;
   g_nextCandleColorConfirmEnabled = InpConfirmarCorProximaVela;
   g_requireCloseInsideBand = InpExigirFechamentoDentroBanda;
   _ApplyFilterPreset(BB_FILTER_PRESET_M5);
   _LoadSharedSignalMode();
   _LoadSharedTrendFilterEnabled();
   _LoadSharedEmaPeriods();
   _LoadSharedTrendLookback();
   _LoadSharedRsiPresetSettings();
   _LoadSharedBandPresetSettings();
   _LoadSharedFilterPreset();
   _LoadSharedPatternToggles();
   _LoadSharedSkipUntilLossEnabled();
   _LoadSharedInvertSignalDirection();
   _LoadSharedPreCloseEnabled();
   _LoadSharedSmartEntryEnabled();
   _LoadSharedSmartEntryOffsetPips();
   _LoadSharedSignalCooldownEnabled();
   _LoadSharedNextCandleColorConfirmEnabled();
   _LoadSharedRequireCloseInsideBand();
   if(InpLogsDetalhados)
      Print("EA Bollinger Candles Bridge iniciado. fonte=", _ResolveSignalFonte(""), " tf=", _GetTimeframeString(),
            " sessao=", _SessionOpenStatusText());
   _DeleteObjectsByPrefix("BB_SIG_");
   _DeleteObjectsByPrefix("BB_PAT_");
   _DeleteObjectsByPrefix("BB_TOUCH_");
   if(Bars > 2)
      g_lastClosedBarTime = Time[1];
   _UpdateBollingerVisuals();
   _CreateChartUi();
   if(InpBackfillAoIniciar)
      _BackfillHistoricalVisuals();
   _SyncGlobalScoreboard();
   return(INIT_SUCCEEDED);
}

void OnDeinit(const int reason)
{
   _ClearGalePending();
   _WriteBacktestReportTxt();
   if(_UseMasterUiMode() && _CurrentMasterUiChartId() == ChartID())
      GlobalVariableDel(_SharedMasterUiChartKey());
   _DeleteBollingerVisuals();
   _DeleteObjectsByPrefix("BB_SIG_");
   _DeleteObjectsByPrefix("BB_PAT_");
   _DeleteObjectsByPrefix("BB_TOUCH_");
   _DeleteChartUi();
   _DeleteGlobalScoreboard();
}

void OnTick()
{
   _EnsureMasterUiChartRegistration();
   if(Bars < MathMax(10, InpPeriodoBandas + 5)) return;
   bool visualsChanged = false;
   bool sharedConfigChanged = _LoadSharedSignalMode();
   if(_LoadSharedTrendFilterEnabled()) sharedConfigChanged = true;
   if(_LoadSharedEmaPeriods()) sharedConfigChanged = true;
   if(_LoadSharedTrendLookback()) sharedConfigChanged = true;
   if(_LoadSharedRsiPresetSettings()) sharedConfigChanged = true;
   if(_LoadSharedBandPresetSettings()) sharedConfigChanged = true;
   if(_LoadSharedFilterPreset()) sharedConfigChanged = true;
   if(_LoadSharedPatternToggles()) sharedConfigChanged = true;
   if(_LoadSharedSkipUntilLossEnabled()) sharedConfigChanged = true;
   if(_LoadSharedInvertSignalDirection()) sharedConfigChanged = true;
   if(_LoadSharedPreCloseEnabled()) sharedConfigChanged = true;
   if(_LoadSharedSmartEntryEnabled()) sharedConfigChanged = true;
   if(_LoadSharedSmartEntryOffsetPips()) sharedConfigChanged = true;
   if(_LoadSharedSignalCooldownEnabled()) sharedConfigChanged = true;
   if(_LoadSharedNextCandleColorConfirmEnabled()) sharedConfigChanged = true;
   if(sharedConfigChanged)
   {
      _RebuildSignalVisuals();
      visualsChanged = true;
   }
   else
   {
      _UpdateBollingerVisuals();
      visualsChanged = true;
   }
   if(!sharedConfigChanged)
   {
      _SyncGlobalScoreboard();
      _RefreshChartUi();
   }
   _ProcessPendingVirtualResult();
   _ProcessPendingGaleVirtualResult();
   _ProcessSkipCyclePending();
   _ProcessSmartEntryPending();
   _TryPreCloseSignal();

   datetime closedBarTime = iTime(_Symbol, _Period, 1);
   if(closedBarTime <= 0 || closedBarTime == g_lastClosedBarTime) return;
   g_lastClosedBarTime = closedBarTime;
   _OnNewClosedBar();
   visualsChanged = true;
   if(visualsChanged)
      ChartRedraw(0);
}

void OnChartEvent(const int id, const long &lparam, const double &dparam, const string &sparam)
{
   if(id == CHARTEVENT_CUSTOM + BB_EVENT_FORCE_SCORE_REFRESH && sparam == "BB_FORCE_SCORE_REFRESH")
   {
      _SyncGlobalScoreboard();
      _RefreshChartUi();
      return;
   }

   if(id == CHARTEVENT_CUSTOM + BB_EVENT_FORCE_CONFIG_REFRESH && sparam == "BB_FORCE_CONFIG_REFRESH")
   {
      bool changed = _LoadSharedSignalMode();
      if(_LoadSharedTrendFilterEnabled()) changed = true;
      if(_LoadSharedEmaPeriods()) changed = true;
      if(_LoadSharedTrendLookback()) changed = true;
      if(_LoadSharedRsiPresetSettings()) changed = true;
      if(_LoadSharedBandPresetSettings()) changed = true;
      if(_LoadSharedFilterPreset()) changed = true;
      if(_LoadSharedPatternToggles()) changed = true;
      if(_LoadSharedSkipUntilLossEnabled()) changed = true;
      if(_LoadSharedInvertSignalDirection()) changed = true;
      if(_LoadSharedPreCloseEnabled()) changed = true;
      if(_LoadSharedSmartEntryEnabled()) changed = true;
      if(_LoadSharedSmartEntryOffsetPips()) changed = true;
      if(_LoadSharedSignalCooldownEnabled()) changed = true;
      if(_LoadSharedNextCandleColorConfirmEnabled()) changed = true;
      if(_LoadSharedRequireCloseInsideBand()) changed = true;
      if(changed)
         _RebuildSignalVisuals();
      else
      {
         _SyncGlobalScoreboard();
         _RefreshChartUi();
      }
      return;
   }

   if(!InpExibirUiGrafico) return;
   if(id != CHARTEVENT_OBJECT_CLICK) return;
   if(StringFind(sparam, "BB_UI_") == 0)
      _BroadcastScoreboardRefresh();

   if(sparam == "BB_UI_MODE_TOUCH_RSI")
   {
      _SetSignalMode(BB_SIGNAL_TOUCH_RSI, true);
      return;
   }

   if(sparam == "BB_UI_MODE_TOUCH_ONLY")
   {
      _SetSignalMode(BB_SIGNAL_TOUCH_ONLY, true);
      return;
   }

   if(sparam == "BB_UI_MODE_TOUCH_RSI_PATTERN")
   {
      _SetSignalMode(BB_SIGNAL_TOUCH_RSI_PATTERN, true);
      return;
   }

   if(sparam == "BB_UI_MODE_TOUCH_PATTERN")
   {
      _SetSignalMode(BB_SIGNAL_TOUCH_PATTERN, true);
      return;
   }

   if(sparam == "BB_UI_TREND_TOGGLE")
   {
      _ToggleTrendFilter();
      return;
   }

   if(sparam == "BB_UI_INVERT_SIGNAL_TOGGLE")
   {
      _ToggleInvertSignalDirection();
      return;
   }

   if(sparam == "BB_UI_SMART_ENTRY_TOGGLE")
   {
      _ToggleSmartEntry();
      return;
   }

   if(sparam == "BB_UI_SMART_ENTRY_PIPS_DEC")
   {
      _AdjustSmartEntryOffsetPips(-0.5);
      return;
   }

   if(sparam == "BB_UI_SMART_ENTRY_PIPS_INC")
   {
      _AdjustSmartEntryOffsetPips(0.5);
      return;
   }

   if(sparam == "BB_UI_TREND_LOOKBACK_DEC")
   {
      _AdjustTrendLookback(-5);
      return;
   }

   if(sparam == "BB_UI_TREND_LOOKBACK_INC")
   {
      _AdjustTrendLookback(5);
      return;
   }

   if(sparam == "BB_UI_EMA_SLOW_DEC")
   {
      _AdjustEmaSlowPeriod(-1);
      return;
   }

   if(sparam == "BB_UI_EMA_SLOW_INC")
   {
      _AdjustEmaSlowPeriod(1);
      return;
   }

   if(sparam == "BB_UI_FILTER_PRESET")
   {
      _ToggleFilterPreset();
      return;
   }

   if(sparam == "BB_UI_FILTER_PRESET_M5")
   {
      _SetFilterPreset(BB_FILTER_PRESET_M5);
      return;
   }

   if(sparam == "BB_UI_FILTER_PRESET_M15")
   {
      _SetFilterPreset(BB_FILTER_PRESET_M15);
      return;
   }

   if(sparam == "BB_UI_RESET_DEFAULTS")
   {
      _ResetUiDefaults();
      return;
   }

   if(sparam == "BB_UI_RSI_PERIOD_DEC")
   {
      _AdjustPresetRsiPeriod(-1);
      return;
   }

   if(sparam == "BB_UI_RSI_PERIOD_INC")
   {
      _AdjustPresetRsiPeriod(1);
      return;
   }

   if(sparam == "BB_UI_RSI_OS_DEC")
   {
      _AdjustPresetRsiOversold(-1.0);
      return;
   }

   if(sparam == "BB_UI_RSI_OS_INC")
   {
      _AdjustPresetRsiOversold(1.0);
      return;
   }

   if(sparam == "BB_UI_RSI_OB_DEC")
   {
      _AdjustPresetRsiOverbought(-1.0);
      return;
   }

   if(sparam == "BB_UI_RSI_OB_INC")
   {
      _AdjustPresetRsiOverbought(1.0);
      return;
   }

   if(sparam == "BB_UI_BAND_NEAR_DEC")
   {
      _AdjustPresetBandNearTolerance(-1);
      return;
   }

   if(sparam == "BB_UI_BAND_NEAR_INC")
   {
      _AdjustPresetBandNearTolerance(1);
      return;
   }

   if(sparam == "BB_UI_BAND_PEN_DEC")
   {
      _AdjustPresetBandPenetration(-1);
      return;
   }

   if(sparam == "BB_UI_BAND_PEN_INC")
   {
      _AdjustPresetBandPenetration(1);
      return;
   }

   if(sparam == "BB_UI_SKIP_CYCLE_TOGGLE")
   {
      _ToggleSkipUntilLossCycle();
      return;
   }

   if(sparam == "BB_UI_PRECLOSE_TOGGLE")
   {
      _TogglePreClose();
      return;
   }

   if(sparam == "BB_UI_SIGNAL_COOLDOWN_TOGGLE")
   {
      _ToggleSignalCooldown();
      return;
   }

   if(sparam == "BB_UI_NEXT_CANDLE_COLOR_TOGGLE")
   {
      _ToggleNextCandleColorConfirm();
      return;
   }

   if(sparam == "BB_UI_REQUIRE_CLOSE_IN_BAND_TOGGLE")
   {
      _ToggleRequireCloseInsideBand();
      return;
   }

   if(_HandlePatternToggleClick(sparam))
      return;
}

int _VisualHistoryBars()
{
   return(MathMax(10, MathMax(InpCandlesDesenharBandas, InpCandlesBackfill)));
}

void _UpdateBollingerVisuals()
{
   bool drawBands = InpDesenharBandas;
   bool drawEma = (InpDesenharLinhasEmaFiltro && g_useEmaTrendFilter);
   if(!drawBands && !drawEma)
   {
      _DeleteBollingerVisuals();
      return;
   }

   int barsToDraw = _VisualHistoryBars();
   int maxShift = MathMin(Bars - 2, barsToDraw);
   if(maxShift < 2) return;

   for(int shift = 1; shift <= maxShift; shift++)
   {
      datetime t1 = Time[shift + 1];
      datetime t2 = Time[shift];
      if(drawBands)
      {
         double upper1 = iBands(_Symbol, _Period, InpPeriodoBandas, InpDesvioBandas, InpDeslocamentoBandas, InpPrecoAplicadoBandas, MODE_UPPER, shift + 1);
         double upper2 = iBands(_Symbol, _Period, InpPeriodoBandas, InpDesvioBandas, InpDeslocamentoBandas, InpPrecoAplicadoBandas, MODE_UPPER, shift);
         double middle1 = iBands(_Symbol, _Period, InpPeriodoBandas, InpDesvioBandas, InpDeslocamentoBandas, InpPrecoAplicadoBandas, MODE_MAIN, shift + 1);
         double middle2 = iBands(_Symbol, _Period, InpPeriodoBandas, InpDesvioBandas, InpDeslocamentoBandas, InpPrecoAplicadoBandas, MODE_MAIN, shift);
         double lower1 = iBands(_Symbol, _Period, InpPeriodoBandas, InpDesvioBandas, InpDeslocamentoBandas, InpPrecoAplicadoBandas, MODE_LOWER, shift + 1);
         double lower2 = iBands(_Symbol, _Period, InpPeriodoBandas, InpDesvioBandas, InpDeslocamentoBandas, InpPrecoAplicadoBandas, MODE_LOWER, shift);

         _UpsertBandSegment("BB_UPPER_", shift, t1, upper1, t2, upper2, InpCorBandaSuperior);
         _UpsertBandSegment("BB_MIDDLE_", shift, t1, middle1, t2, middle2, InpCorBandaCentral);
         _UpsertBandSegment("BB_LOWER_", shift, t1, lower1, t2, lower2, InpCorBandaInferior);
      }

      if(drawEma)
      {
         double emaSlow1 = iMA(_Symbol, _Period, MathMax(2, g_emaSlowPeriodCurrent), 0, MODE_EMA, PRICE_CLOSE, shift + 1);
         double emaSlow2 = iMA(_Symbol, _Period, MathMax(2, g_emaSlowPeriodCurrent), 0, MODE_EMA, PRICE_CLOSE, shift);

         _UpsertVisualSegment("BB_EMA_SLOW_", shift, t1, emaSlow1, t2, emaSlow2, InpCorEmaLenta, InpEspessuraEmaFiltro);
      }
   }

   if(drawBands)
   {
      _DeleteUnusedBandSegments("BB_UPPER_", maxShift);
      _DeleteUnusedBandSegments("BB_MIDDLE_", maxShift);
      _DeleteUnusedBandSegments("BB_LOWER_", maxShift);
   }
   else
   {
      _DeleteUnusedBandSegments("BB_UPPER_", 1);
      _DeleteUnusedBandSegments("BB_MIDDLE_", 1);
      _DeleteUnusedBandSegments("BB_LOWER_", 1);
   }

   if(drawEma)
   {
      _DeleteUnusedBandSegments("BB_EMA_SLOW_", maxShift);
   }
   else
   {
      _DeleteUnusedBandSegments("BB_EMA_SLOW_", 1);
   }
   ChartRedraw(0);
}

void _UpsertVisualSegment(string prefix, int index, datetime t1, double p1, datetime t2, double p2, color lineColor, int lineWidth)
{
   if(t1 <= 0 || t2 <= 0 || p1 <= 0.0 || p2 <= 0.0) return;
   string name = prefix + IntegerToString(index);
   if(ObjectFind(0, name) < 0)
      ObjectCreate(0, name, OBJ_TREND, 0, t1, p1, t2, p2);
   else
   {
      ObjectMove(0, name, 0, t1, p1);
      ObjectMove(0, name, 1, t2, p2);
   }
   ObjectSetInteger(0, name, OBJPROP_RAY, false);
   ObjectSetInteger(0, name, OBJPROP_COLOR, lineColor);
   ObjectSetInteger(0, name, OBJPROP_WIDTH, lineWidth);
   ObjectSetInteger(0, name, OBJPROP_STYLE, STYLE_SOLID);
   ObjectSetInteger(0, name, OBJPROP_BACK, false);
   ObjectSetInteger(0, name, OBJPROP_HIDDEN, true);
   ObjectSetInteger(0, name, OBJPROP_SELECTABLE, false);
   ObjectSetInteger(0, name, OBJPROP_SELECTED, false);
}

void _UpsertBandSegment(string prefix, int index, datetime t1, double p1, datetime t2, double p2, color lineColor)
{
   _UpsertVisualSegment(prefix, index, t1, p1, t2, p2, lineColor, InpEspessuraBandas);
}

void _DeleteUnusedBandSegments(string prefix, int usedMaxShift)
{
   int start = MathMax(1, usedMaxShift + 1);
   int stop = MathMax(start + 50, MathMax(_VisualHistoryBars(), Bars) + 50);
   for(int i = start; i <= stop; i++)
   {
      string name = prefix + IntegerToString(i);
      if(ObjectFind(0, name) >= 0)
         ObjectDelete(0, name);
   }
}

void _DeleteBollingerVisuals()
{
   _DeleteUnusedBandSegments("BB_UPPER_", 1);
   _DeleteUnusedBandSegments("BB_MIDDLE_", 1);
   _DeleteUnusedBandSegments("BB_LOWER_", 1);
   _DeleteUnusedBandSegments("BB_EMA_SLOW_", 1);
   ChartRedraw(0);
}

void _CreateUiLabel(string name, string text, int x, int y, color c, int fontSize)
{
   if(ObjectFind(0, name) < 0)
      ObjectCreate(0, name, OBJ_LABEL, 0, 0, 0);
   ObjectSetInteger(0, name, OBJPROP_CORNER, InpUiCanto);
   ObjectSetInteger(0, name, OBJPROP_XDISTANCE, x);
   ObjectSetInteger(0, name, OBJPROP_YDISTANCE, y);
   ObjectSetString(0, name, OBJPROP_TEXT, text);
   ObjectSetInteger(0, name, OBJPROP_COLOR, c);
   ObjectSetInteger(0, name, OBJPROP_FONTSIZE, fontSize);
   ObjectSetInteger(0, name, OBJPROP_HIDDEN, false);
   ObjectSetInteger(0, name, OBJPROP_SELECTABLE, false);
}

void _CreateUiButton(string name, string text, int x, int y, int w, int h, color bg, color fg)
{
   if(ObjectFind(0, name) < 0)
      ObjectCreate(0, name, OBJ_BUTTON, 0, 0, 0);
   ObjectSetInteger(0, name, OBJPROP_CORNER, InpUiCanto);
   ObjectSetInteger(0, name, OBJPROP_XDISTANCE, x);
   ObjectSetInteger(0, name, OBJPROP_YDISTANCE, y);
   ObjectSetInteger(0, name, OBJPROP_XSIZE, w);
   ObjectSetInteger(0, name, OBJPROP_YSIZE, h);
   ObjectSetString(0, name, OBJPROP_TEXT, text);
   ObjectSetInteger(0, name, OBJPROP_BGCOLOR, bg);
   ObjectSetInteger(0, name, OBJPROP_COLOR, fg);
   ObjectSetInteger(0, name, OBJPROP_BORDER_COLOR, clrDimGray);
   ObjectSetInteger(0, name, OBJPROP_HIDDEN, false);
   ObjectSetInteger(0, name, OBJPROP_SELECTABLE, false);
   ObjectSetInteger(0, name, OBJPROP_SELECTED, false);
}

void _CreateUiBox(string name, int x, int y, int w, int h, color bg, color border)
{
   if(ObjectFind(0, name) < 0)
      ObjectCreate(0, name, OBJ_RECTANGLE_LABEL, 0, 0, 0);
   ObjectSetInteger(0, name, OBJPROP_CORNER, InpUiCanto);
   ObjectSetInteger(0, name, OBJPROP_XDISTANCE, x);
   ObjectSetInteger(0, name, OBJPROP_YDISTANCE, y);
   ObjectSetInteger(0, name, OBJPROP_XSIZE, w);
   ObjectSetInteger(0, name, OBJPROP_YSIZE, h);
   ObjectSetInteger(0, name, OBJPROP_BGCOLOR, bg);
   ObjectSetInteger(0, name, OBJPROP_BORDER_COLOR, border);
   ObjectSetInteger(0, name, OBJPROP_HIDDEN, false);
   ObjectSetInteger(0, name, OBJPROP_SELECTABLE, false);
   ObjectSetInteger(0, name, OBJPROP_SELECTED, false);
}

void _CreateUiLabelCorner(string name, string text, int x, int y, color c, int fontSize, int corner)
{
   if(ObjectFind(0, name) < 0)
      ObjectCreate(0, name, OBJ_LABEL, 0, 0, 0);
   ObjectSetInteger(0, name, OBJPROP_CORNER, corner);
   ObjectSetInteger(0, name, OBJPROP_XDISTANCE, x);
   ObjectSetInteger(0, name, OBJPROP_YDISTANCE, y);
   ObjectSetString(0, name, OBJPROP_TEXT, text);
   ObjectSetInteger(0, name, OBJPROP_COLOR, c);
   ObjectSetInteger(0, name, OBJPROP_FONTSIZE, fontSize);
   ObjectSetInteger(0, name, OBJPROP_HIDDEN, false);
   ObjectSetInteger(0, name, OBJPROP_SELECTABLE, false);
}

void _CreateUiBoxCorner(string name, int x, int y, int w, int h, color bg, color border, int corner)
{
   if(ObjectFind(0, name) < 0)
      ObjectCreate(0, name, OBJ_RECTANGLE_LABEL, 0, 0, 0);
   ObjectSetInteger(0, name, OBJPROP_CORNER, corner);
   ObjectSetInteger(0, name, OBJPROP_XDISTANCE, x);
   ObjectSetInteger(0, name, OBJPROP_YDISTANCE, y);
   ObjectSetInteger(0, name, OBJPROP_XSIZE, w);
   ObjectSetInteger(0, name, OBJPROP_YSIZE, h);
   ObjectSetInteger(0, name, OBJPROP_BGCOLOR, bg);
   ObjectSetInteger(0, name, OBJPROP_BORDER_COLOR, border);
   ObjectSetInteger(0, name, OBJPROP_HIDDEN, false);
   ObjectSetInteger(0, name, OBJPROP_SELECTABLE, false);
   ObjectSetInteger(0, name, OBJPROP_SELECTED, false);
}

int _ScoreboardTopRightX(int panelW)
{
   int chartW = (int)ChartGetInteger(0, CHART_WIDTH_IN_PIXELS, 0);
   if(chartW <= 0) chartW = 1200;
   int margin = 12;
   int x = chartW - panelW - margin;
   if(x < margin) x = margin;
   return(x);
}

void _CreateChartUi()
{
   _RefreshChartUi();
}

void _RefreshChartUi()
{
   bool showFullUi = _ShouldShowFullChartUi();
   bool showLocalOnlyScore = _ShouldShowLocalOnlyScoreUi();
   if(!showFullUi && !showLocalOnlyScore)
   {
      _DeleteChartUi();
      return;
   }

   if(!showFullUi)
   {
      _DeleteMainControlUi();
      _DeleteExtendedScoreUi();
      _RenderLocalScoreUiTopRight();
      return;
   }

   int x = InpUiPosicaoX;
   int y = InpUiPosicaoY;
   bool touchOnly = (g_signalModeCurrent == BB_SIGNAL_TOUCH_ONLY);
   bool touchRsi = (g_signalModeCurrent == BB_SIGNAL_TOUCH_RSI);
   bool touchPattern = (g_signalModeCurrent == BB_SIGNAL_TOUCH_PATTERN);
   bool touchRsiPattern = (g_signalModeCurrent == BB_SIGNAL_TOUCH_RSI_PATTERN);
   _CreateUiLabel("BB_UI_TITLE", "Modo do sinal", x, y, clrWhite, 9);
   _CreateUiButton("BB_UI_MODE_TOUCH_ONLY",
      "Toque",
      x,
      y + 16,
      InpUiLarguraBotao,
      InpUiAlturaBotao,
      (touchOnly ? clrDarkSlateBlue : C'45,45,45'),
      clrWhite);
   _CreateUiButton("BB_UI_MODE_TOUCH_RSI",
      "Toque + RSI",
      x,
      y + 16 + InpUiAlturaBotao + 4,
      InpUiLarguraBotao,
      InpUiAlturaBotao,
      (touchRsi ? clrDarkGreen : C'45,45,45'),
      clrWhite);
   _CreateUiButton("BB_UI_MODE_TOUCH_PATTERN",
      "Toque + Padrao",
      x,
      y + 16 + (InpUiAlturaBotao + 4) * 2,
      InpUiLarguraBotao,
      InpUiAlturaBotao,
      (touchPattern ? clrDarkGoldenrod : C'45,45,45'),
      clrWhite);
   _CreateUiButton("BB_UI_MODE_TOUCH_RSI_PATTERN",
      "Toque + RSI + Padrao",
      x,
      y + 16 + (InpUiAlturaBotao + 4) * 3,
      InpUiLarguraBotao,
      InpUiAlturaBotao,
      (touchRsiPattern ? clrDarkBlue : C'45,45,45'),
      clrWhite);
   _CreateUiLabel("BB_UI_INFO",
      (touchOnly ? "Modo atual: toque" : (touchRsi ? "Modo atual: toque + RSI" : (touchPattern ? "Modo atual: toque + padrao" : "Modo atual: toque + RSI + padrao"))),
      x,
      y + 16 + (InpUiAlturaBotao + 4) * 4 + 2,
      clrSilver,
      8);
   int trendY = y + 16 + (InpUiAlturaBotao + 4) * 4 + 15;
   int trendW = MathMax(InpUiLarguraBotao + 90, 240);
   _CreateUiBox("BB_UI_TREND_BOX", x - 4, trendY - 2, trendW, 20, C'25,25,25', clrDimGray);
   _CreateUiButton("BB_UI_TREND_TOGGLE",
      (g_useEmaTrendFilter ? "Filtro EMA: ON" : "Filtro EMA: OFF"),
      x + trendW + 6,
      trendY - 1,
      108,
      20,
      (g_useEmaTrendFilter ? clrDarkGreen : C'55,55,55'),
      clrWhite);
   _CreateUiLabel("BB_UI_TREND",
      _TrendStatusText(1),
      x + 4,
      trendY + 2,
      clrGold,
      9);
   _CreateUiLabel("BB_UI_TREND_LOOKBACK_LABEL",
      "Candles tendencia: " + IntegerToString(g_trendSlopeLookbackCurrent),
      x + 4,
      trendY + 22,
      clrWhite,
      8);
   _CreateUiButton("BB_UI_TREND_LOOKBACK_DEC", "-5", x + trendW + 6, trendY + 21, 50, 18, C'60,60,60', clrWhite);
   _CreateUiButton("BB_UI_TREND_LOOKBACK_INC", "+5", x + trendW + 64, trendY + 21, 50, 18, C'60,60,60', clrWhite);
   _CreateUiButton("BB_UI_FILTER_PRESET_M5",
      "Preset: M5",
      x,
      trendY + 44,
      84,
      20,
      (g_filterPresetCurrent == BB_FILTER_PRESET_M5 ? clrDarkGreen : C'55,55,55'),
      clrWhite);
   _CreateUiButton("BB_UI_FILTER_PRESET_M15",
      "Preset: M15",
      x + 88,
      trendY + 44,
      88,
      20,
      (g_filterPresetCurrent == BB_FILTER_PRESET_M15 ? clrDarkGreen : C'55,55,55'),
      clrWhite);
   _CreateUiButton("BB_UI_FILTER_PRESET",
      "Alternar preset",
      x + 180,
      trendY + 44,
      102,
      20,
      C'55,55,55',
      clrWhite);
   _CreateUiButton("BB_UI_RESET_DEFAULTS",
      "Reset padrao",
      x + InpUiLarguraBotao + 190,
      trendY + 44,
      98,
      20,
      C'80,45,45',
      clrWhite);
   _CreateUiLabel("BB_UI_FILTER_INFO",
      _CurrentFilterConfigText(),
      x + InpUiLarguraBotao + 32,
      trendY + 63,
      clrSilver,
      8);
   int emaX = x + InpUiLarguraBotao + 126;
   _CreateUiLabel("BB_UI_EMA_ACTIVE_INFO", "Ajuste EMA do filtro de tendencia", emaX, trendY + 66, clrSilver, 8);
   _CreateUiLabel("BB_UI_EMA_SLOW_LABEL", "EMA tendencia: " + IntegerToString(g_emaSlowPeriodCurrent), emaX, trendY + 82, clrWhite, 8);
   _CreateUiButton("BB_UI_EMA_SLOW_DEC", "-1", emaX + 108, trendY + 79, 40, 18, C'60,60,60', clrWhite);
   _CreateUiButton("BB_UI_EMA_SLOW_INC", "+1", emaX + 152, trendY + 79, 40, 18, C'60,60,60', clrWhite);
   _CreateUiLabel("BB_UI_RSI_ACTIVE_INFO", "Ajuste RSI do preset ativo", x + 4, trendY + 66, clrSilver, 8);
   _CreateUiLabel("BB_UI_RSI_PERIOD_LABEL", "Periodo: " + IntegerToString(g_rsiPeriodCurrent), x + 4, trendY + 82, clrWhite, 8);
   _CreateUiButton("BB_UI_RSI_PERIOD_DEC", "-1", x + InpUiLarguraBotao + 32, trendY + 79, 40, 18, C'60,60,60', clrWhite);
   _CreateUiButton("BB_UI_RSI_PERIOD_INC", "+1", x + InpUiLarguraBotao + 76, trendY + 79, 40, 18, C'60,60,60', clrWhite);
   _CreateUiLabel("BB_UI_RSI_OS_LABEL", "Sobrevenda: " + DoubleToString(g_rsiOversoldCurrent, 0), x + 4, trendY + 100, clrWhite, 8);
   _CreateUiButton("BB_UI_RSI_OS_DEC", "-1", x + InpUiLarguraBotao + 32, trendY + 97, 40, 18, C'60,60,60', clrWhite);
   _CreateUiButton("BB_UI_RSI_OS_INC", "+1", x + InpUiLarguraBotao + 76, trendY + 97, 40, 18, C'60,60,60', clrWhite);
   _CreateUiLabel("BB_UI_RSI_OB_LABEL", "Sobrecompra: " + DoubleToString(g_rsiOverboughtCurrent, 0), x + 4, trendY + 118, clrWhite, 8);
   _CreateUiButton("BB_UI_RSI_OB_DEC", "-1", x + InpUiLarguraBotao + 32, trendY + 115, 40, 18, C'60,60,60', clrWhite);
   _CreateUiButton("BB_UI_RSI_OB_INC", "+1", x + InpUiLarguraBotao + 76, trendY + 115, 40, 18, C'60,60,60', clrWhite);
   _CreateUiLabel("BB_UI_BAND_ACTIVE_INFO", "Ajuste da banda do preset ativo", x + 4, trendY + 136, clrSilver, 8);
   _CreateUiLabel("BB_UI_BAND_NEAR_LABEL", "Quase toque: " + IntegerToString(g_bandNearToleranceCurrent), x + 4, trendY + 152, clrWhite, 8);
   _CreateUiButton("BB_UI_BAND_NEAR_DEC", "-1", x + InpUiLarguraBotao + 32, trendY + 149, 40, 18, C'60,60,60', clrWhite);
   _CreateUiButton("BB_UI_BAND_NEAR_INC", "+1", x + InpUiLarguraBotao + 76, trendY + 149, 40, 18, C'60,60,60', clrWhite);
   _CreateUiLabel("BB_UI_BAND_PEN_LABEL", "Penetr. minima: " + IntegerToString(g_bandMinPenetrationCurrent), x + 4, trendY + 170, clrWhite, 8);
   _CreateUiButton("BB_UI_BAND_PEN_DEC", "-1", x + InpUiLarguraBotao + 32, trendY + 167, 40, 18, C'60,60,60', clrWhite);
   _CreateUiButton("BB_UI_BAND_PEN_INC", "+1", x + InpUiLarguraBotao + 76, trendY + 167, 40, 18, C'60,60,60', clrWhite);
   _CreateUiButton("BB_UI_REQUIRE_CLOSE_IN_BAND_TOGGLE",
      (g_requireCloseInsideBand ? "Fecha dentro banda: ON" : "Fecha dentro banda: OFF"),
      x,
      trendY + 194,
      InpUiLarguraBotao + 24,
      20,
      (g_requireCloseInsideBand ? clrDarkGreen : C'55,55,55'),
      clrWhite);
   _CreateUiLabel("BB_UI_REQUIRE_CLOSE_IN_BAND_INFO",
      "Exige fechamento do candle pelo lado interno da Bollinger",
      x + InpUiLarguraBotao + 32,
      trendY + 197,
      clrSilver,
      8);
   _CreateUiButton("BB_UI_SKIP_CYCLE_TOGGLE",
      "Skip loss: " + _SkipLossModeText(g_skipUntilLossMode),
      x,
      trendY + 218,
      InpUiLarguraBotao + 24,
      20,
      (_IsSkipLossEnabled() ? clrDarkGreen : C'55,55,55'),
      clrWhite);
   int skipBoxX = x + InpUiLarguraBotao + 18;
   int skipBoxY = y + 16;
   _CreateUiBox("BB_UI_SKIP_STATUS_BOX", skipBoxX - 6, skipBoxY - 2, 230, 86, C'25,25,25', clrDimGray);
   _CreateUiLabel("BB_UI_SKIP_CYCLE_INFO", _SkipCycleStatusLine1(), skipBoxX, skipBoxY + 1, clrWhite, 8);
   _CreateUiLabel("BB_UI_SKIP_STATE", _SkipCycleStatusLine2(), skipBoxX, skipBoxY + 15, _SkipCycleStateColor(), 8);
   _CreateUiLabel("BB_UI_SKIP_EVAL", _SkipCycleStatusLine3(), skipBoxX, skipBoxY + 29, _SkipCycleEvalColor(), 8);
   _CreateUiLabel("BB_UI_SKIP_ANALYSIS", _SkipCycleStatusLine4(), skipBoxX, skipBoxY + 43, clrWhite, 8);
   _CreateUiLabel("BB_UI_SKIP_LAST", _SkipCycleStatusLine5(), skipBoxX, skipBoxY + 57, clrSilver, 8);
   string sessionTxt = _SessionOpenStatusText();
   _CreateUiLabel("BB_UI_SESSION_BLOCK", sessionTxt, skipBoxX, skipBoxY + 71,
      (StringFind(sessionTxt, "BLOQUEADO") >= 0 ? clrOrangeRed : clrGold), 8);
   _CreateUiButton("BB_UI_PRECLOSE_TOGGLE",
      (g_preCloseEnabled ? "Entrada antecip.: ON" : "Entrada antecip.: OFF"),
      x,
      trendY + 242,
      InpUiLarguraBotao + 24,
      20,
      (g_preCloseEnabled ? clrDarkGreen : C'55,55,55'),
      clrWhite);
   _CreateUiLabel("BB_UI_PRECLOSE_INFO",
      _PreCloseStatusText(),
      x + InpUiLarguraBotao + 32,
      trendY + 245,
      clrSilver,
      8);
   _CreateUiButton("BB_UI_SIGNAL_COOLDOWN_TOGGLE",
      (g_enableSignalCooldown ? "Pausa entre sinais: ON" : "Pausa entre sinais: OFF"),
      x,
      trendY + 266,
      InpUiLarguraBotao + 24,
      20,
      (g_enableSignalCooldown ? clrDarkGreen : C'55,55,55'),
      clrWhite);
   _CreateUiLabel("BB_UI_SIGNAL_COOLDOWN_INFO",
      "Espera " + IntegerToString(MathMax(0, InpMinutosEntreSinaisMesmoAtivo)) + " min antes de repetir sinal no ativo",
      x + InpUiLarguraBotao + 32,
      trendY + 269,
      clrSilver,
      8);
   _CreateUiButton("BB_UI_NEXT_CANDLE_COLOR_TOGGLE",
      (g_nextCandleColorConfirmEnabled ? "Confirmar prox. vela: ON" : "Confirmar prox. vela: OFF"),
      x,
      trendY + 290,
      InpUiLarguraBotao + 24,
      20,
      (g_nextCandleColorConfirmEnabled ? clrDarkGreen : C'55,55,55'),
      clrWhite);
   _CreateUiLabel("BB_UI_NEXT_CANDLE_COLOR_INFO",
      _NextCandleColorConfirmStatusText(),
      x + InpUiLarguraBotao + 32,
      trendY + 293,
      clrSilver,
      8);
   _CreateUiButton("BB_UI_INVERT_SIGNAL_TOGGLE",
      (g_invertSignalDirection ? "Inverter sinal: ON" : "Inverter sinal: OFF"),
      x,
      trendY + 314,
      InpUiLarguraBotao + 24,
      20,
      (g_invertSignalDirection ? clrDarkOrange : C'55,55,55'),
      clrWhite);
   _CreateUiLabel("BB_UI_INVERT_SIGNAL_INFO",
      "Inverte o sinal, o historico, os placares e o painel",
      x + InpUiLarguraBotao + 32,
      trendY + 317,
      clrSilver,
      8);
   _CreateUiButton("BB_UI_SMART_ENTRY_TOGGLE",
      (g_smartEntryEnabled ? "Entrada intelig.: ON" : "Entrada intelig.: OFF"),
      x,
      trendY + 338,
      InpUiLarguraBotao + 24,
      20,
      (g_smartEntryEnabled ? clrDarkGreen : C'55,55,55'),
      clrWhite);
   _CreateUiLabel("BB_UI_SMART_ENTRY_INFO",
      "ARM + espera taxa melhor no MT4 antes do EXECUTE (todos os ativos)",
      x + InpUiLarguraBotao + 32,
      trendY + 341,
      clrSilver,
      8);
   _CreateUiLabel("BB_UI_SMART_ENTRY_PIPS_LABEL",
      "Offset taxa: " + DoubleToString(g_smartEntryOffsetPips, 1) + " pips",
      x + 4,
      trendY + 362,
      clrWhite,
      8);
   _CreateUiButton("BB_UI_SMART_ENTRY_PIPS_DEC", "-0.5", x + InpUiLarguraBotao + 32, trendY + 359, 44, 18, C'60,60,60', clrWhite);
   _CreateUiButton("BB_UI_SMART_ENTRY_PIPS_INC", "+0.5", x + InpUiLarguraBotao + 80, trendY + 359, 44, 18, C'60,60,60', clrWhite);
   _CreateUiLabel("BB_UI_SMART_ENTRY_PIPS_INFO",
      "PUT sobe / CALL cai vs abertura (todos os ativos)",
      x + InpUiLarguraBotao + 128,
      trendY + 362,
      clrSilver,
      8);

   int patternY = trendY + 386;
   int patternW = MathMax(68, (InpUiLarguraBotao / 2) - 4);
   int gap = 4;
   _CreateUiLabel("BB_UI_PATTERNS_TITLE", "Padroes ligados", x, patternY, clrWhite, 9);
   patternY += 16;
   _CreatePatternToggleButton("BB_UI_PAT_BULL_ENG", "Engolfo Alta", x, patternY, patternW, g_enableBullishEngulfing, true);
   _CreatePatternToggleButton("BB_UI_PAT_BEAR_ENG", "Engolfo Baixa", x + patternW + gap, patternY, patternW, g_enableBearishEngulfing, false);
   patternY += InpUiAlturaBotao + 4;
   _CreatePatternToggleButton("BB_UI_PAT_HARAMI_ALTA", "Harami Alta", x, patternY, patternW, g_enableHaramiAlta, true);
   _CreatePatternToggleButton("BB_UI_PAT_HARAMI_BAIXA", "Harami Baixa", x + patternW + gap, patternY, patternW, g_enableHaramiBaixa, false);
   patternY += InpUiAlturaBotao + 4;
   _CreatePatternToggleButton("BB_UI_PAT_HAMMER", "Martelo", x, patternY, patternW, g_enableHammer, true);
   _CreatePatternToggleButton("BB_UI_PAT_STAR", "Estrela", x + patternW + gap, patternY, patternW, g_enableShootingStar, false);
   patternY += InpUiAlturaBotao + 4;
   _CreatePatternToggleButton("BB_UI_PAT_DOJI", "Doji", x, patternY, patternW, g_enableDoji, true);
   _CreatePatternToggleButton("BB_UI_PAT_PIERCING", "Piercing", x + patternW + gap, patternY, patternW, g_enablePiercingLine, true);
   patternY += InpUiAlturaBotao + 4;
   _CreatePatternToggleButton("BB_UI_PAT_DARK", "Nuvem Negra", x, patternY, patternW, g_enableDarkCloudCover, false);
   _CreatePatternToggleButton("BB_UI_PAT_MORNING", "Estrela Manha", x + patternW + gap, patternY, patternW, g_enableMorningStar, true);
   patternY += InpUiAlturaBotao + 4;
   _CreatePatternToggleButton("BB_UI_PAT_EVENING", "Estrela Noite", x, patternY, patternW, g_enableEveningStar, false);

   if(InpExibirPlacares)
      _RenderFullScoreUiTopRight();
   else
      _DeleteScoreUi();
}

void _DeleteChartUi()
{
   _DeleteMainControlUi();
   _DeleteScoreUi();
}

void _RebuildSignalVisuals()
{
   _DeleteObjectsByPrefix("BB_SIG_");
   _DeleteObjectsByPrefix("BB_PAT_");
   _DeleteObjectsByPrefix("BB_TOUCH_");
   _ResetLocalScores();
   _UpdateBollingerVisuals();
   if(InpBackfillAoIniciar)
      _BackfillHistoricalVisuals();
   _SyncGlobalScoreboard();
   _RefreshChartUi();
   ChartRedraw(0);
}

void _SetSignalMode(ENUM_BB_SIGNAL_MODE newMode, bool redraw)
{
   if(g_signalModeCurrent == newMode)
   {
      _SyncGlobalScoreboard();
      _RefreshChartUi();
      _BroadcastScoreboardRefresh();
      _BroadcastConfigRefresh();
      return;
   }

   g_signalModeCurrent = newMode;
   GlobalVariableSet(_SharedSignalModeKey(), (double)g_signalModeCurrent);
   if(InpLogsDetalhados)
      Print("UI: modo do sinal alterado para ", _SignalModeName(g_signalModeCurrent));
   _BumpGlobalScoreRevision();
   _RefreshChartUi();
   if(redraw)
      _RebuildSignalVisuals();
   _BroadcastScoreboardRefresh();
   _BroadcastConfigRefresh();
}

string _SignalModeName(ENUM_BB_SIGNAL_MODE mode)
{
   if(mode == BB_SIGNAL_TOUCH_ONLY) return("toque");
   if(mode == BB_SIGNAL_TOUCH_RSI) return("toque+rsi");
   if(mode == BB_SIGNAL_TOUCH_PATTERN) return("toque+padrao");
   return("toque+rsi+padrao");
}

string _SharedSignalModeKey()
{
   return("BB_CFG_SIGNAL_MODE");
}

bool _LoadSharedSignalMode()
{
   string key = _SharedSignalModeKey();
   int current = (int)g_signalModeCurrent;
   if(!GlobalVariableCheck(key))
   {
      GlobalVariableSet(key, current);
      return(false);
   }

   int shared = (int)MathRound(GlobalVariableGet(key));
   if(shared < (int)BB_SIGNAL_TOUCH_ONLY || shared > (int)BB_SIGNAL_TOUCH_RSI_PATTERN)
      shared = (int)InpModoSinal;
   if(shared == current) return(false);

   g_signalModeCurrent = (ENUM_BB_SIGNAL_MODE)shared;
   return(true);
}

string _FilterPresetName(ENUM_BB_FILTER_PRESET preset)
{
   if(preset == BB_FILTER_PRESET_M5) return("M5");
   return("M15");
}

string _CurrentFilterConfigText()
{
   return("RSI " + IntegerToString(g_rsiPeriodCurrent) + " " +
          DoubleToString(g_rsiOversoldCurrent, 0) + "/" +
          DoubleToString(g_rsiOverboughtCurrent, 0) +
          " | EMA: " + IntegerToString(g_emaSlowPeriodCurrent) +
          " | Quase toque: " + IntegerToString(g_bandNearToleranceCurrent) +
          " | Penetr. minima: " + IntegerToString(g_bandMinPenetrationCurrent) +
          " | Fecha dentro: " + string(g_requireCloseInsideBand ? "ON" : "OFF"));
}

double _ClampRsiOversoldValue(double value, double overboughtValue)
{
   double maxAllowed = MathMin(49.0, overboughtValue - 2.0);
   return(MathMax(1.0, MathMin(maxAllowed, value)));
}

double _ClampRsiOverboughtValue(double value, double oversoldValue)
{
   double minAllowed = MathMax(51.0, oversoldValue + 2.0);
   return(MathMax(minAllowed, MathMin(99.0, value)));
}

string _SkipCycleStateLabel(int st)
{
   int requiredLosses = MathMax(1, g_skipUntilLossMode);
   int currentState = MathMax(0, st);
   if(currentState >= requiredLosses) return("LIBERAR PROXIMO");
   return(StringFormat("AGUARD. LOSS %d/%d", currentState, requiredLosses));
}

int _NormalizeSkipLossMode(int mode)
{
   if(mode <= BB_SKIP_MODE_DISABLED) return(BB_SKIP_MODE_DISABLED);
   if(mode >= BB_SKIP_MODE_WAIT_2_LOSSES) return(BB_SKIP_MODE_WAIT_2_LOSSES);
   return(BB_SKIP_MODE_WAIT_1_LOSS);
}

bool _IsSkipLossEnabled()
{
   return(_NormalizeSkipLossMode(g_skipUntilLossMode) != BB_SKIP_MODE_DISABLED);
}

int _SkipLossRequiredLosses()
{
   int mode = _NormalizeSkipLossMode(g_skipUntilLossMode);
   if(mode == BB_SKIP_MODE_WAIT_2_LOSSES) return(2);
   if(mode == BB_SKIP_MODE_WAIT_1_LOSS) return(1);
   return(0);
}

bool _ShouldSendSkipCycleSignal(int st)
{
   int requiredLosses = _SkipLossRequiredLosses();
   if(requiredLosses <= 0) return(false);
   return(MathMax(0, st) >= requiredLosses);
}

string _SkipLossModeText(int mode)
{
   int normMode = _NormalizeSkipLossMode(mode);
   if(normMode == BB_SKIP_MODE_WAIT_1_LOSS) return("PULAR 1 LOSS");
   if(normMode == BB_SKIP_MODE_WAIT_2_LOSSES) return("PULAR 2 LOSS");
   return("DESATIVADO");
}

int _GetSkipCycleState()
{
   string key = _SharedSkipCycleStateKey();
   if(!GlobalVariableCheck(key))
   {
      GlobalVariableSet(key, BB_SKIP_WAIT_LOSS);
      return(BB_SKIP_WAIT_LOSS);
   }
   return((int)MathRound(GlobalVariableGet(key)));
}

void _SetSkipCycleState(int st)
{
   int requiredLosses = _SkipLossRequiredLosses();
   int value = MathMax(0, st);
   if(requiredLosses > 0 && value > requiredLosses)
      value = requiredLosses;
   GlobalVariableSet(_SharedSkipCycleStateKey(), double(value));
}

int _SkipCycleNextStateFromResult(string resultValue, int currentState)
{
   string resultNorm = _ToLower(StringTrimLeft(StringTrimRight(resultValue)));
   int requiredLosses = _SkipLossRequiredLosses();
   if(requiredLosses <= 0) return(BB_SKIP_WAIT_LOSS);
   if(resultNorm == "loss")
   {
      int nextState = MathMax(0, currentState) + 1;
      if(nextState > requiredLosses)
         nextState = requiredLosses;
      return(nextState);
   }
   return(BB_SKIP_WAIT_LOSS);
}

string _SkipCycleStatusText()
{
   if(!_IsSkipLossEnabled()) return("Skip loss: DESATIVADO");
   return("Skip loss: " + _SkipLossModeText(g_skipUntilLossMode) + " | " + _SkipCycleStateLabel(_GetSkipCycleState()) +
          (_SharedSkipCyclePendingActive() ? " | avaliando" : ""));
}

string _FmtMMSS(int seconds)
{
   int s = MathMax(0, seconds);
   int mm = s / 60;
   int ss = s % 60;
   return(StringFormat("%02d:%02d", mm, ss));
}

bool _AnyEvaluationPendingLocal()
{
   return(g_pendingActive || g_skipPendingActive || g_galePendingActive || g_smartEntryActive);
}

int _EvaluationRemainingSeconds()
{
   datetime barTime = 0;
   if(g_skipPendingActive)
      barTime = g_skipPendingEntryBarTime;
   else if(g_pendingActive)
      barTime = g_pendingEntryBarTime;
   else if(g_galePendingActive)
      barTime = g_galePendingEntryBarTime;
   if(barTime <= 0) return(-1);
   return((int)((barTime + _CurrentTfSeconds()) - TimeCurrent()));
}

string _SkipCycleStatusLine1()
{
   return("Skip loss: " + _SkipLossModeText(g_skipUntilLossMode));
}

string _SkipCycleStatusLine2()
{
   if(!_IsSkipLossEnabled()) return("Estado: NORMAL");
   return("Estado geral: " + _SkipCycleStateLabel(_GetSkipCycleState()));
}

color _SkipCycleStateColor()
{
   if(!_IsSkipLossEnabled()) return(clrSilver);
   return(_ShouldSendSkipCycleSignal(_GetSkipCycleState()) ? clrLime : clrTomato);
}

string _SkipCycleStatusLine3()
{
   bool localPending = _AnyEvaluationPendingLocal();
   bool sharedPending = _SharedSkipCyclePendingActive();
   string line = "Avaliando: " + string((localPending || sharedPending) ? "SIM" : "NAO");
   int rem = _EvaluationRemainingSeconds();
   if(rem >= 0)
      line += "  Fecha em " + _FmtMMSS(rem);
   else if(sharedPending)
      line += "  outro grafico";
   return(line);
}

color _SkipCycleEvalColor()
{
   if(_AnyEvaluationPendingLocal() || _SharedSkipCyclePendingActive())
      return(clrGold);
   return(clrSilver);
}

string _SkipCycleStatusLine4()
{
   if(g_skipPendingActive)
   {
      string mode = (g_skipPendingSent ? "sent" : "virtual");
      string patt = (StringLen(g_skipPendingPattern) > 0 ? " " + _PatternShortLabel(g_skipPendingPattern) : "");
      return("Em analise: " + _Symbol + " " + _GetTimeframeString() + " " +
             (g_skipPendingIsCall ? "CALL" : "PUT") + patt + " [" + mode + "]");
   }
   if(g_smartEntryActive)
   {
      string patt3 = (StringLen(g_smartEntryPattern) > 0 ? " " + _PatternShortLabel(g_smartEntryPattern) : "");
      int rem = (g_smartEntryDeadline > 0 ? (int)(g_smartEntryDeadline - TimeCurrent()) : -1);
      return("Aguardando taxa: " + _Symbol + " " + g_smartEntryTf + " " +
             (g_smartEntryIsCall ? "CALL" : "PUT") + patt3 +
             " alvo=" + DoubleToString(g_smartEntryTargetPrice, Digits) +
             (rem >= 0 ? " rest=" + IntegerToString(rem) + "s" : ""));
   }
   if(g_pendingActive)
   {
      string patt2 = (StringLen(g_pendingPattern) > 0 ? " " + _PatternShortLabel(g_pendingPattern) : "");
      return("Em analise: " + _Symbol + " " + _GetTimeframeString() + " " +
             (g_pendingIsCall ? "CALL" : "PUT") + patt2 + " [sent]");
   }
   if(_SharedSkipCyclePendingActive() && !g_skipPendingActive)
      return("Em analise: pendencia anterior deste ativo");
   return("Em analise: nenhum");
}

string _SkipCycleStatusLine5()
{
   if(StringLen(g_skipLastResult) == 0) return("Ultimo: -");
   return("Ultimo: " + g_skipLastResult +
          (StringLen(g_skipLastSymbol) > 0 ? " " + g_skipLastSymbol : "") +
          " [" + (g_skipLastSent ? "sent" : "virtual") + "]");
}

string _PreCloseStatusText()
{
   return("Entrada antecipada: " + string(g_preCloseEnabled ? "ON" : "OFF") +
          " | Antecedencia: " + IntegerToString(MathMax(1, InpPreCloseSegundos)) + "s");
}

int _GmtMinutesOfDay(datetime ts)
{
   datetime gmtTs = ts;
   if(gmtTs <= 0)
      gmtTs = TimeGMT();
   else
   {
      datetime localNow = TimeCurrent();
      datetime gmtNow = TimeGMT();
      int drift = (int)(gmtNow - localNow);
      gmtTs = ts + drift;
   }
   gmtTs += InpAjusteGmtHoras * 3600;
   int h = TimeHour(gmtTs);
   int m = TimeMinute(gmtTs);
   return(h * 60 + m);
}

int _ParseHmmToMinutes(string token)
{
   string t = StringTrimLeft(StringTrimRight(token));
   if(StringLen(t) < 3) return(-1);
   int colon = StringFind(t, ":");
   if(colon <= 0) return(-1);
   int h = (int)StringToInteger(StringSubstr(t, 0, colon));
   int m = (int)StringToInteger(StringSubstr(t, colon + 1));
   if(h < 0 || h > 23 || m < 0 || m > 59) return(-1);
   return(h * 60 + m);
}

bool _MinutesInSessionWindow(int nowMin, int openMin, int beforeMin, int afterMin)
{
   int start = openMin - beforeMin;
   int end = openMin + afterMin;
   if(nowMin >= start && nowMin < end)
      return(true);
   if(start < 0 && (nowMin >= (start + 1440) || nowMin < end))
      return(true);
   if(end > 1440 && (nowMin >= start || nowMin < (end - 1440)))
      return(true);
   return(false);
}

string _SessionOpenBlockReason(datetime ts)
{
   if(!InpBloquearAberturaSessao)
      return("");

   int afterMin = MathMax(1, InpJanelaAposAberturaMin);
   int beforeMin = MathMax(0, InpJanelaAntesAberturaMin);
   int nowMin = _GmtMinutesOfDay(ts);

   if(InpBloquearAsia && _MinutesInSessionWindow(nowMin, 0, beforeMin, afterMin))
      return("Asia/Toquio 00:00 GMT");
   if(InpBloquearLondres && _MinutesInSessionWindow(nowMin, 8 * 60, beforeMin, afterMin))
      return("Londres 08:00 GMT");
   if(InpBloquearNovaYork && _MinutesInSessionWindow(nowMin, 13 * 60, beforeMin, afterMin))
      return("Nova York 13:00 GMT");
   if(InpBloquearSydney && _MinutesInSessionWindow(nowMin, 22 * 60, beforeMin, afterMin))
      return("Sydney 22:00 GMT");

   string extras = StringTrimLeft(StringTrimRight(InpHorariosExtrasGmt));
   if(StringLen(extras) > 0)
   {
      string parts[];
      int n = StringSplit(extras, ',', parts);
      for(int i = 0; i < n; i++)
      {
         int openMin = _ParseHmmToMinutes(parts[i]);
         if(openMin < 0) continue;
         if(_MinutesInSessionWindow(nowMin, openMin, beforeMin, afterMin))
            return("horario extra " + StringTrimLeft(StringTrimRight(parts[i])) + " GMT");
      }
   }
   return("");
}

bool _IsSessionOpenBlocked(datetime ts, string context)
{
   string reason = _SessionOpenBlockReason(ts);
   if(StringLen(reason) == 0)
      return(false);
   if(InpLogsDetalhados)
   {
      static datetime s_lastSessionBlockLog = 0;
      datetime nowTs = (ts > 0 ? ts : TimeCurrent());
      if(s_lastSessionBlockLog <= 0 || (nowTs - s_lastSessionBlockLog) >= 60)
      {
         s_lastSessionBlockLog = nowTs;
         Print("Abertura de sessao: sinal bloqueado. motivo=", reason,
               " contexto=", context,
               " janela=", IntegerToString(MathMax(0, InpJanelaAntesAberturaMin)),
               "+", IntegerToString(MathMax(1, InpJanelaAposAberturaMin)), "min GMT");
      }
   }
   return(true);
}

string _SessionOpenStatusText()
{
   if(!InpBloquearAberturaSessao)
      return("Sessoes: filtro OFF");
   string reason = _SessionOpenBlockReason(TimeCurrent());
   if(StringLen(reason) > 0)
      return("Sessoes: BLOQUEADO " + reason);
   return("Sessoes: livre | janela " + IntegerToString(MathMax(1, InpJanelaAposAberturaMin)) + "min");
}

void _ApplyFilterPreset(ENUM_BB_FILTER_PRESET preset)
{
   g_filterPresetCurrent = preset;
   if(preset == BB_FILTER_PRESET_M5)
   {
      g_rsiPeriodCurrent = MathMax(2, g_rsiPeriodM5Current);
      g_rsiOversoldCurrent = _ClampRsiOversoldValue(g_rsiOversoldM5Current, g_rsiOverboughtM5Current);
      g_rsiOverboughtCurrent = _ClampRsiOverboughtValue(g_rsiOverboughtM5Current, g_rsiOversoldCurrent);
      g_bandNearToleranceCurrent = MathMax(0, g_bandNearToleranceM5Current);
      g_bandMinPenetrationCurrent = MathMax(0, g_bandMinPenetrationM5Current);
      return;
   }

   g_rsiPeriodCurrent = MathMax(2, g_rsiPeriodM15Current);
   g_rsiOversoldCurrent = _ClampRsiOversoldValue(g_rsiOversoldM15Current, g_rsiOverboughtM15Current);
   g_rsiOverboughtCurrent = _ClampRsiOverboughtValue(g_rsiOverboughtM15Current, g_rsiOversoldCurrent);
   g_bandNearToleranceCurrent = MathMax(0, g_bandNearToleranceM15Current);
   g_bandMinPenetrationCurrent = MathMax(0, g_bandMinPenetrationM15Current);
}

void _CreatePatternToggleButton(string name, string text, int x, int y, int w, bool enabled, bool bullishBias)
{
   color bg = C'45,45,45';
   if(enabled)
      bg = (bullishBias ? clrDarkGreen : clrFireBrick);
   _CreateUiButton(name, text, x, y, w, InpUiAlturaBotao, bg, clrWhite);
}

void _LoadPatternTogglesFromInputs()
{
   g_enableBullishEngulfing = InpAtivarEngolfoAlta;
   g_enableBearishEngulfing = InpAtivarEngolfoBaixa;
   g_enableHaramiAlta = InpAtivarHaramiAlta;
   g_enableHaramiBaixa = InpAtivarHaramiBaixa;
   g_enableHammer = InpAtivarMartelo;
   g_enableShootingStar = InpAtivarEstrelaCadente;
   g_enableDoji = InpAtivarDoji;
   g_enablePiercingLine = InpAtivarLinhaPerfurante;
   g_enableDarkCloudCover = InpAtivarNuvemNegra;
   g_enableMorningStar = InpAtivarEstrelaManha;
   g_enableEveningStar = InpAtivarEstrelaNoite;
}

int _PatternToggleMask()
{
   int mask = 0;
   if(g_enableBullishEngulfing)   mask |= 1;
   if(g_enableBearishEngulfing)   mask |= 2;
   if(g_enableHammer)             mask |= 4;
   if(g_enableShootingStar)       mask |= 8;
   if(g_enableDoji)               mask |= 16;
   if(g_enablePiercingLine)       mask |= 32;
   if(g_enableDarkCloudCover)     mask |= 64;
   if(g_enableMorningStar)        mask |= 128;
   if(g_enableEveningStar)        mask |= 256;
   if(g_enableHaramiAlta)         mask |= 512;
   if(g_enableHaramiBaixa)        mask |= 1024;
   return(mask);
}

void _ApplyPatternToggleMask(int mask)
{
   g_enableBullishEngulfing = ((mask & 1) != 0);
   g_enableBearishEngulfing = ((mask & 2) != 0);
   g_enableHammer = ((mask & 4) != 0);
   g_enableShootingStar = ((mask & 8) != 0);
   g_enableDoji = ((mask & 16) != 0);
   g_enablePiercingLine = ((mask & 32) != 0);
   g_enableDarkCloudCover = ((mask & 64) != 0);
   g_enableMorningStar = ((mask & 128) != 0);
   g_enableEveningStar = ((mask & 256) != 0);
   g_enableHaramiAlta = ((mask & 512) != 0);
   g_enableHaramiBaixa = ((mask & 1024) != 0);
}

bool _HandlePatternToggleClick(string name)
{
   if(name == "BB_UI_PAT_BULL_ENG")
   {
      _TogglePatternFlag(g_enableBullishEngulfing, "engolfo de alta");
      return(true);
   }
   if(name == "BB_UI_PAT_BEAR_ENG")
   {
      _TogglePatternFlag(g_enableBearishEngulfing, "engolfo de baixa");
      return(true);
   }
   if(name == "BB_UI_PAT_HARAMI_ALTA")
   {
      _TogglePatternFlag(g_enableHaramiAlta, "harami de alta");
      return(true);
   }
   if(name == "BB_UI_PAT_HARAMI_BAIXA")
   {
      _TogglePatternFlag(g_enableHaramiBaixa, "harami de baixa");
      return(true);
   }
   if(name == "BB_UI_PAT_HAMMER")
   {
      _TogglePatternFlag(g_enableHammer, "martelo");
      return(true);
   }
   if(name == "BB_UI_PAT_STAR")
   {
      _TogglePatternFlag(g_enableShootingStar, "estrela cadente");
      return(true);
   }
   if(name == "BB_UI_PAT_DOJI")
   {
      _TogglePatternFlag(g_enableDoji, "doji");
      return(true);
   }
   if(name == "BB_UI_PAT_PIERCING")
   {
      _TogglePatternFlag(g_enablePiercingLine, "piercing line");
      return(true);
   }
   if(name == "BB_UI_PAT_DARK")
   {
      _TogglePatternFlag(g_enableDarkCloudCover, "dark cloud cover");
      return(true);
   }
   if(name == "BB_UI_PAT_MORNING")
   {
      _TogglePatternFlag(g_enableMorningStar, "morning star");
      return(true);
   }
   if(name == "BB_UI_PAT_EVENING")
   {
      _TogglePatternFlag(g_enableEveningStar, "evening star");
      return(true);
   }
   return(false);
}

void _TogglePatternFlag(bool &flag, string label)
{
   flag = !flag;
   GlobalVariableSet(_SharedPatternToggleMaskKey(), _PatternToggleMask());
   if(InpLogsDetalhados)
      Print("UI: padrao ", label, " = ", (flag ? "ON" : "OFF"));
   _BumpGlobalScoreRevision();
   _RebuildSignalVisuals();
   _BroadcastConfigRefresh();
}

void _ToggleTrendFilter()
{
   g_useEmaTrendFilter = !g_useEmaTrendFilter;
   GlobalVariableSet(_SharedTrendFilterEnabledKey(), (g_useEmaTrendFilter ? 1.0 : 0.0));
   if(InpLogsDetalhados)
      Print("UI: filtro EMA = ", (g_useEmaTrendFilter ? "ON" : "OFF"));
   _BumpGlobalScoreRevision();
   _RebuildSignalVisuals();
   _BroadcastConfigRefresh();
}

void _ToggleInvertSignalDirection()
{
   g_invertSignalDirection = !g_invertSignalDirection;
   GlobalVariableSet(_SharedInvertSignalDirectionKey(), (g_invertSignalDirection ? 1.0 : 0.0));
   if(InpLogsDetalhados)
      Print("UI: inversao de sinal = ", (g_invertSignalDirection ? "ON" : "OFF"));
   _BumpGlobalScoreRevision();
   _RebuildSignalVisuals();
   _BroadcastConfigRefresh();
}

string _SharedTrendLookbackKey()
{
   return("BB_CFG_TREND_LOOKBACK");
}

string _SharedTrendFilterEnabledKey()
{
   return("BB_CFG_TREND_FILTER_ENABLED");
}

string _SharedEmaSlowPeriodKey()
{
   return("BB_CFG_EMA_SLOW_PERIOD");
}

string _SharedFilterPresetKey()
{
   return("BB_CFG_FILTER_PRESET");
}

string _SharedRsiPeriodKey(ENUM_BB_FILTER_PRESET preset)
{
   return("BB_CFG_RSI_PERIOD_" + _FilterPresetName(preset));
}

string _SharedRsiOversoldKey(ENUM_BB_FILTER_PRESET preset)
{
   return("BB_CFG_RSI_OS_" + _FilterPresetName(preset));
}

string _SharedRsiOverboughtKey(ENUM_BB_FILTER_PRESET preset)
{
   return("BB_CFG_RSI_OB_" + _FilterPresetName(preset));
}

string _SharedBandNearToleranceKey(ENUM_BB_FILTER_PRESET preset)
{
   return("BB_CFG_BAND_NEAR_" + _FilterPresetName(preset));
}

string _SharedBandPenetrationKey(ENUM_BB_FILTER_PRESET preset)
{
   return("BB_CFG_BAND_PEN_" + _FilterPresetName(preset));
}

string _SharedPatternToggleMaskKey()
{
   return("BB_CFG_PATTERN_MASK");
}

string _SharedSkipUntilLossEnabledKey()
{
   return("BB_CFG_SKIP_UNTIL_LOSS_ENABLED");
}

string _SharedInvertSignalDirectionKey()
{
   return("BB_CFG_INVERT_SIGNAL_DIRECTION");
}

string _SkipCycleSymbolTfSuffix()
{
   string sym = _Symbol;
   StringToUpper(sym);
   StringReplace(sym, ".", "_");
   StringReplace(sym, "#", "_");
   StringReplace(sym, " ", "_");
   return(sym + "_" + _GetTimeframeString());
}

// Contador de losses compartilhado no placar geral (todos os ativos).
string _SharedSkipCycleStateKey()
{
   return("BB_SKIP_CYCLE_STATE");
}

// Avaliacao virtual apenas do ativo que gerou o sinal (nao trava outros graficos).
string _SharedSkipCyclePendingKey()
{
   return("BB_SKIP_CYCLE_PENDING_UNTIL_" + _SkipCycleSymbolTfSuffix());
}

string _SharedPreCloseEnabledKey()
{
   return("BB_CFG_PRECLOSE_ENABLED");
}

string _SharedSmartEntryEnabledKey()
{
   return("BB_CFG_SMART_ENTRY_ENABLED");
}

string _SharedSmartEntryOffsetPipsKey()
{
   return("BB_CFG_SMART_ENTRY_OFFSET_PIPS");
}

string _SharedSignalCooldownEnabledKey()
{
   return("BB_CFG_SIGNAL_COOLDOWN_ENABLED");
}

string _SharedNextCandleColorConfirmEnabledKey()
{
   return("BB_CFG_NEXT_CANDLE_COLOR_CONFIRM_ENABLED");
}

string _SharedRequireCloseInsideBandKey()
{
   return("BB_CFG_REQUIRE_CLOSE_IN_BAND");
}

bool _LoadSharedSingleRsiPreset(ENUM_BB_FILTER_PRESET preset, int &periodValue, double &oversoldValue, double &overboughtValue)
{
   bool changed = false;
   string periodKey = _SharedRsiPeriodKey(preset);
   string oversoldKey = _SharedRsiOversoldKey(preset);
   string overboughtKey = _SharedRsiOverboughtKey(preset);

   int currentPeriod = MathMax(2, periodValue);
   if(!GlobalVariableCheck(periodKey))
      GlobalVariableSet(periodKey, currentPeriod);
   int sharedPeriod = MathMax(2, (int)MathRound(GlobalVariableGet(periodKey)));
   if(sharedPeriod != currentPeriod)
   {
      periodValue = sharedPeriod;
      changed = true;
   }

   double currentOversold = oversoldValue;
   if(!GlobalVariableCheck(oversoldKey))
      GlobalVariableSet(oversoldKey, currentOversold);
   double sharedOversold = GlobalVariableGet(oversoldKey);
   if(MathAbs(sharedOversold - currentOversold) > 0.0001)
   {
      oversoldValue = sharedOversold;
      changed = true;
   }

   double currentOverbought = overboughtValue;
   if(!GlobalVariableCheck(overboughtKey))
      GlobalVariableSet(overboughtKey, currentOverbought);
   double sharedOverbought = GlobalVariableGet(overboughtKey);
   if(MathAbs(sharedOverbought - currentOverbought) > 0.0001)
   {
      overboughtValue = sharedOverbought;
      changed = true;
   }

   oversoldValue = _ClampRsiOversoldValue(oversoldValue, overboughtValue);
   overboughtValue = _ClampRsiOverboughtValue(overboughtValue, oversoldValue);
   return(changed);
}

bool _LoadSharedRsiPresetSettings()
{
   bool changed = false;
   if(_LoadSharedSingleRsiPreset(BB_FILTER_PRESET_M15, g_rsiPeriodM15Current, g_rsiOversoldM15Current, g_rsiOverboughtM15Current))
      changed = true;
   if(_LoadSharedSingleRsiPreset(BB_FILTER_PRESET_M5, g_rsiPeriodM5Current, g_rsiOversoldM5Current, g_rsiOverboughtM5Current))
      changed = true;
   if(changed)
      _ApplyFilterPreset(g_filterPresetCurrent);
   return(changed);
}

bool _LoadSharedSingleBandPreset(ENUM_BB_FILTER_PRESET preset, int &nearValue, int &penValue)
{
   bool changed = false;
   string nearKey = _SharedBandNearToleranceKey(preset);
   string penKey = _SharedBandPenetrationKey(preset);

   int currentNear = MathMax(0, nearValue);
   if(!GlobalVariableCheck(nearKey))
      GlobalVariableSet(nearKey, currentNear);
   int sharedNear = MathMax(0, (int)MathRound(GlobalVariableGet(nearKey)));
   if(sharedNear != currentNear)
   {
      nearValue = sharedNear;
      changed = true;
   }

   int currentPen = MathMax(0, penValue);
   if(!GlobalVariableCheck(penKey))
      GlobalVariableSet(penKey, currentPen);
   int sharedPen = MathMax(0, (int)MathRound(GlobalVariableGet(penKey)));
   if(sharedPen != currentPen)
   {
      penValue = sharedPen;
      changed = true;
   }
   return(changed);
}

bool _LoadSharedBandPresetSettings()
{
   bool changed = false;
   if(_LoadSharedSingleBandPreset(BB_FILTER_PRESET_M15, g_bandNearToleranceM15Current, g_bandMinPenetrationM15Current))
      changed = true;
   if(_LoadSharedSingleBandPreset(BB_FILTER_PRESET_M5, g_bandNearToleranceM5Current, g_bandMinPenetrationM5Current))
      changed = true;
   if(changed)
      _ApplyFilterPreset(g_filterPresetCurrent);
   return(changed);
}

bool _LoadSharedTrendLookback()
{
   string key = _SharedTrendLookbackKey();
   int current = MathMax(1, g_trendSlopeLookbackCurrent);
   if(!GlobalVariableCheck(key))
   {
      GlobalVariableSet(key, current);
      return(false);
   }
   int shared = MathMax(1, (int)GlobalVariableGet(key));
   if(shared == current) return(false);
   g_trendSlopeLookbackCurrent = shared;
   return(true);
}

bool _LoadSharedTrendFilterEnabled()
{
   string key = _SharedTrendFilterEnabledKey();
   bool current = g_useEmaTrendFilter;
   if(!GlobalVariableCheck(key))
   {
      GlobalVariableSet(key, (current ? 1.0 : 0.0));
      return(false);
   }

   bool shared = (MathRound(GlobalVariableGet(key)) != 0);
   if(shared == current) return(false);
   g_useEmaTrendFilter = shared;
   return(true);
}

bool _LoadSharedEmaPeriods()
{
   bool changed = false;
   string slowKey = _SharedEmaSlowPeriodKey();

   int currentSlow = MathMax(2, g_emaSlowPeriodCurrent);
   if(!GlobalVariableCheck(slowKey))
      GlobalVariableSet(slowKey, currentSlow);

   int sharedSlow = MathMax(2, (int)MathRound(GlobalVariableGet(slowKey)));
   if(sharedSlow != currentSlow)
   {
      g_emaSlowPeriodCurrent = sharedSlow;
      changed = true;
   }
   return(changed);
}

bool _LoadSharedFilterPreset()
{
   string key = _SharedFilterPresetKey();
   int current = (int)g_filterPresetCurrent;
   if(!GlobalVariableCheck(key))
   {
      GlobalVariableSet(key, current);
      return(false);
   }

   int shared = (int)GlobalVariableGet(key);
   if(shared != (int)BB_FILTER_PRESET_M5)
      shared = (int)BB_FILTER_PRESET_M15;
   if(shared == current) return(false);

   _ApplyFilterPreset((ENUM_BB_FILTER_PRESET)shared);
   return(true);
}

bool _LoadSharedPatternToggles()
{
   string key = _SharedPatternToggleMaskKey();
   int current = _PatternToggleMask();
   if(!GlobalVariableCheck(key))
   {
      GlobalVariableSet(key, current);
      return(false);
   }

   int shared = (int)MathRound(GlobalVariableGet(key));
   if(shared == current) return(false);
   _ApplyPatternToggleMask(shared);
   return(true);
}

bool _LoadSharedSkipUntilLossEnabled()
{
   string key = _SharedSkipUntilLossEnabledKey();
   int current = _NormalizeSkipLossMode(g_skipUntilLossMode);
   if(!GlobalVariableCheck(key))
   {
      GlobalVariableSet(key, double(current));
      return(false);
   }

   int shared = _NormalizeSkipLossMode((int)MathRound(GlobalVariableGet(key)));
   if(shared == current) return(false);
   g_skipUntilLossMode = shared;
   g_skipUntilLossEnabled = _IsSkipLossEnabled();
   if(!_IsSkipLossEnabled())
   {
      _ClearLocalSkipCyclePending();
      _ClearSharedSkipCyclePending();
      _SetSkipCycleState(BB_SKIP_WAIT_LOSS);
   }
   return(true);
}

bool _LoadSharedInvertSignalDirection()
{
   string key = _SharedInvertSignalDirectionKey();
   bool current = g_invertSignalDirection;
   if(!GlobalVariableCheck(key))
   {
      GlobalVariableSet(key, (current ? 1.0 : 0.0));
      return(false);
   }

   bool shared = (MathRound(GlobalVariableGet(key)) != 0);
   if(shared == current) return(false);
   g_invertSignalDirection = shared;
   return(true);
}

bool _LoadSharedPreCloseEnabled()
{
   string key = _SharedPreCloseEnabledKey();
   bool current = g_preCloseEnabled;
   if(!GlobalVariableCheck(key))
   {
      GlobalVariableSet(key, (current ? 1.0 : 0.0));
      return(false);
   }

   bool shared = (MathRound(GlobalVariableGet(key)) != 0);
   if(shared == current) return(false);
   g_preCloseEnabled = shared;
   return(true);
}

bool _LoadSharedSmartEntryEnabled()
{
   string key = _SharedSmartEntryEnabledKey();
   bool current = g_smartEntryEnabled;
   if(!GlobalVariableCheck(key))
   {
      GlobalVariableSet(key, (current ? 1.0 : 0.0));
      return(false);
   }

   bool shared = (MathRound(GlobalVariableGet(key)) != 0);
   if(shared == current) return(false);
   g_smartEntryEnabled = shared;
   if(!g_smartEntryEnabled && g_smartEntryActive)
      _CancelSmartEntryPending("smart_entry_disabled", Bid);
   return(true);
}

bool _LoadSharedSmartEntryOffsetPips()
{
   string key = _SharedSmartEntryOffsetPipsKey();
   double current = MathMax(0.0, g_smartEntryOffsetPips);
   if(!GlobalVariableCheck(key))
   {
      GlobalVariableSet(key, current);
      return(false);
   }

   double shared = MathMax(0.0, GlobalVariableGet(key));
   if(MathAbs(shared - current) < 0.0000001) return(false);
   g_smartEntryOffsetPips = shared;
   if(g_smartEntryActive)
      g_smartEntryTargetPrice = _SmartEntryTargetPrice(g_smartEntryIsCall, g_smartEntryCandleOpen);
   return(true);
}

bool _LoadSharedSignalCooldownEnabled()
{
   string key = _SharedSignalCooldownEnabledKey();
   bool current = g_enableSignalCooldown;
   if(!GlobalVariableCheck(key))
   {
      GlobalVariableSet(key, (current ? 1.0 : 0.0));
      return(false);
   }

   bool shared = (MathRound(GlobalVariableGet(key)) != 0);
   if(shared == current) return(false);
   g_enableSignalCooldown = shared;
   return(true);
}

bool _LoadSharedNextCandleColorConfirmEnabled()
{
   string key = _SharedNextCandleColorConfirmEnabledKey();
   bool current = g_nextCandleColorConfirmEnabled;
   if(!GlobalVariableCheck(key))
   {
      GlobalVariableSet(key, (current ? 1.0 : 0.0));
      return(false);
   }

   bool shared = (MathRound(GlobalVariableGet(key)) != 0);
   if(shared == current) return(false);
   g_nextCandleColorConfirmEnabled = shared;
   if(!g_nextCandleColorConfirmEnabled)
      _ClearNextCandleColorPending();
   return(true);
}

bool _LoadSharedRequireCloseInsideBand()
{
   string key = _SharedRequireCloseInsideBandKey();
   bool current = g_requireCloseInsideBand;
   if(!GlobalVariableCheck(key))
   {
      GlobalVariableSet(key, (current ? 1.0 : 0.0));
      return(false);
   }

   bool shared = (MathRound(GlobalVariableGet(key)) != 0);
   if(shared == current) return(false);
   g_requireCloseInsideBand = shared;
   return(true);
}

bool _SharedSkipCyclePendingActive()
{
   string key = _SharedSkipCyclePendingKey();
   if(!GlobalVariableCheck(key)) return(false);
   double activeUntil = GlobalVariableGet(key);
   if(activeUntil <= 0.0)
   {
      GlobalVariableDel(key);
      return(false);
   }
   if(TimeCurrent() > 0 && activeUntil < (double)TimeCurrent())
   {
      GlobalVariableDel(key);
      return(false);
   }
   return(true);
}

void _ClearSharedSkipCyclePending()
{
   GlobalVariableDel(_SharedSkipCyclePendingKey());
}

void _ClearLocalSkipCyclePending()
{
   g_skipPendingActive = false;
   g_skipPendingSent = false;
   g_skipPendingIsCall = false;
   g_skipPendingEntryPrice = 0.0;
   g_skipPendingEntryBarTime = 0;
   g_skipPendingSignalTs = 0;
   g_skipPendingSignalKey = "";
   g_skipPendingSignalTf = "";
   g_skipPendingFonte = "";
   g_skipPendingPattern = "";
}

int _CurrentTfSeconds()
{
   int seconds = PeriodSeconds(_Period);
   if(seconds > 0) return(seconds);
   return(MathMax(60, Period() * 60));
}

void _StartSkipCyclePending(bool sent, bool isCall, double entryPrice, datetime entryBarTime, datetime signalTs, string signalKey, string signalTf, string fonte, string pattern)
{
   g_skipPendingActive = true;
   g_skipPendingSent = sent;
   g_skipPendingIsCall = isCall;
   g_skipPendingEntryPrice = entryPrice;
   g_skipPendingEntryBarTime = entryBarTime;
   g_skipPendingSignalTs = signalTs;
   g_skipPendingSignalKey = signalKey;
   g_skipPendingSignalTf = signalTf;
   g_skipPendingFonte = fonte;
   g_skipPendingPattern = pattern;
   datetime activeUntil = (entryBarTime > 0 ? entryBarTime + _CurrentTfSeconds() + 120 : TimeCurrent() + _CurrentTfSeconds() + 120);
   GlobalVariableSet(_SharedSkipCyclePendingKey(), double(activeUntil));
}

void _SetFilterPreset(ENUM_BB_FILTER_PRESET preset)
{
   ENUM_BB_FILTER_PRESET nextPreset = (preset == BB_FILTER_PRESET_M15 ? BB_FILTER_PRESET_M15 : BB_FILTER_PRESET_M5);
   if(g_filterPresetCurrent == nextPreset) return;
   _ApplyFilterPreset(nextPreset);
   GlobalVariableSet(_SharedFilterPresetKey(), (double)g_filterPresetCurrent);
   if(InpLogsDetalhados)
      Print("UI: preset de filtros = ", _FilterPresetName(g_filterPresetCurrent),
            " | ", _CurrentFilterConfigText());
   _BumpGlobalScoreRevision();
   _RebuildSignalVisuals();
   _BroadcastConfigRefresh();
}

void _ToggleFilterPreset()
{
   ENUM_BB_FILTER_PRESET nextPreset = (g_filterPresetCurrent == BB_FILTER_PRESET_M15 ? BB_FILTER_PRESET_M5 : BB_FILTER_PRESET_M15);
   _SetFilterPreset(nextPreset);
}

void _ToggleRequireCloseInsideBand()
{
   g_requireCloseInsideBand = !g_requireCloseInsideBand;
   GlobalVariableSet(_SharedRequireCloseInsideBandKey(), (g_requireCloseInsideBand ? 1.0 : 0.0));
   if(InpLogsDetalhados)
      Print("UI: fechamento dentro da banda = ", (g_requireCloseInsideBand ? "ON" : "OFF"));
   _BumpGlobalScoreRevision();
   _RebuildSignalVisuals();
   _BroadcastConfigRefresh();
}

void _ResetUiDefaults()
{
   g_signalModeCurrent = InpModoSinal;
   GlobalVariableSet(_SharedSignalModeKey(), (double)g_signalModeCurrent);

   g_useEmaTrendFilter = InpUsarFiltroEma;
   GlobalVariableSet(_SharedTrendFilterEnabledKey(), (g_useEmaTrendFilter ? 1.0 : 0.0));

   g_invertSignalDirection = InpInvertSignalDirection;
   GlobalVariableSet(_SharedInvertSignalDirectionKey(), (g_invertSignalDirection ? 1.0 : 0.0));

   g_emaSlowPeriodCurrent = MathMax(2, InpPeriodoEmaLenta);
   GlobalVariableSet(_SharedEmaSlowPeriodKey(), g_emaSlowPeriodCurrent);

   g_trendSlopeLookbackCurrent = MathMax(1, InpLookbackTendencia);
   GlobalVariableSet(_SharedTrendLookbackKey(), g_trendSlopeLookbackCurrent);

   _LoadPatternTogglesFromInputs();
   GlobalVariableSet(_SharedPatternToggleMaskKey(), _PatternToggleMask());

   g_rsiPeriodM15Current = MathMax(2, InpPeriodoRsi);
   g_rsiOversoldM15Current = InpRsiSobrevendido;
   g_rsiOverboughtM15Current = InpRsiSobrecomprado;
   g_rsiPeriodM5Current = MathMax(2, InpPeriodoRsi);
   g_rsiOversoldM5Current = InpRsiSobrevendido;
   g_rsiOverboughtM5Current = InpRsiSobrecomprado;
   GlobalVariableSet(_SharedRsiPeriodKey(BB_FILTER_PRESET_M15), g_rsiPeriodM15Current);
   GlobalVariableSet(_SharedRsiOversoldKey(BB_FILTER_PRESET_M15), g_rsiOversoldM15Current);
   GlobalVariableSet(_SharedRsiOverboughtKey(BB_FILTER_PRESET_M15), g_rsiOverboughtM15Current);
   GlobalVariableSet(_SharedRsiPeriodKey(BB_FILTER_PRESET_M5), g_rsiPeriodM5Current);
   GlobalVariableSet(_SharedRsiOversoldKey(BB_FILTER_PRESET_M5), g_rsiOversoldM5Current);
   GlobalVariableSet(_SharedRsiOverboughtKey(BB_FILTER_PRESET_M5), g_rsiOverboughtM5Current);

   g_bandNearToleranceM15Current = InpToleranciaProximidadeBandaPontos;
   g_bandMinPenetrationM15Current = InpPenetracaoMinimaBandaPontos;
   g_bandNearToleranceM5Current = InpToleranciaProximidadeBandaPontos;
   g_bandMinPenetrationM5Current = InpPenetracaoMinimaBandaPontos;
   GlobalVariableSet(_SharedBandNearToleranceKey(BB_FILTER_PRESET_M15), g_bandNearToleranceM15Current);
   GlobalVariableSet(_SharedBandPenetrationKey(BB_FILTER_PRESET_M15), g_bandMinPenetrationM15Current);
   GlobalVariableSet(_SharedBandNearToleranceKey(BB_FILTER_PRESET_M5), g_bandNearToleranceM5Current);
   GlobalVariableSet(_SharedBandPenetrationKey(BB_FILTER_PRESET_M5), g_bandMinPenetrationM5Current);

   g_filterPresetCurrent = BB_FILTER_PRESET_M5;
   GlobalVariableSet(_SharedFilterPresetKey(), (double)g_filterPresetCurrent);
   _ApplyFilterPreset(g_filterPresetCurrent);

   g_skipUntilLossMode = _NormalizeSkipLossMode((int)InpModoSkipLoss);
   g_skipUntilLossEnabled = _IsSkipLossEnabled();
   GlobalVariableSet(_SharedSkipUntilLossEnabledKey(), double(g_skipUntilLossMode));
   _SetSkipCycleState(BB_SKIP_WAIT_LOSS);
   _ClearSharedSkipCyclePending();
   _ClearLocalSkipCyclePending();

   g_preCloseEnabled = !InpConfirmarCorProximaVela;
   GlobalVariableSet(_SharedPreCloseEnabledKey(), (g_preCloseEnabled ? 1.0 : 0.0));

   g_smartEntryEnabled = InpEntradaInteligente;
   GlobalVariableSet(_SharedSmartEntryEnabledKey(), (g_smartEntryEnabled ? 1.0 : 0.0));
   if(!g_smartEntryEnabled && g_smartEntryActive)
      _CancelSmartEntryPending("smart_entry_disabled", Bid);

   g_smartEntryOffsetPips = MathMax(0.0, InpEntradaInteligentePips);
   GlobalVariableSet(_SharedSmartEntryOffsetPipsKey(), g_smartEntryOffsetPips);
   if(g_smartEntryActive)
      g_smartEntryTargetPrice = _SmartEntryTargetPrice(g_smartEntryIsCall, g_smartEntryCandleOpen);

   g_enableSignalCooldown = InpAtivarCooldownEntreSinais;
   GlobalVariableSet(_SharedSignalCooldownEnabledKey(), (g_enableSignalCooldown ? 1.0 : 0.0));

   g_nextCandleColorConfirmEnabled = InpConfirmarCorProximaVela;
   GlobalVariableSet(_SharedNextCandleColorConfirmEnabledKey(), (g_nextCandleColorConfirmEnabled ? 1.0 : 0.0));
   _ClearNextCandleColorPending();

   g_requireCloseInsideBand = InpExigirFechamentoDentroBanda;
   GlobalVariableSet(_SharedRequireCloseInsideBandKey(), (g_requireCloseInsideBand ? 1.0 : 0.0));

   if(InpLogsDetalhados)
      Print("UI: configuracoes padrao restauradas | modo=", _SignalModeName(g_signalModeCurrent),
            " | preset=", _FilterPresetName(g_filterPresetCurrent),
            " | ", _CurrentFilterConfigText());

   _BumpGlobalScoreRevision();
   _RebuildSignalVisuals();
   _BroadcastScoreboardRefresh();
   _BroadcastConfigRefresh();
}

void _PersistCurrentPresetRsiSettings()
{
   ENUM_BB_FILTER_PRESET preset = g_filterPresetCurrent;
   if(preset == BB_FILTER_PRESET_M5)
   {
      g_rsiPeriodM5Current = MathMax(2, g_rsiPeriodM5Current);
      g_rsiOversoldM5Current = _ClampRsiOversoldValue(g_rsiOversoldM5Current, g_rsiOverboughtM5Current);
      g_rsiOverboughtM5Current = _ClampRsiOverboughtValue(g_rsiOverboughtM5Current, g_rsiOversoldM5Current);
      GlobalVariableSet(_SharedRsiPeriodKey(preset), g_rsiPeriodM5Current);
      GlobalVariableSet(_SharedRsiOversoldKey(preset), g_rsiOversoldM5Current);
      GlobalVariableSet(_SharedRsiOverboughtKey(preset), g_rsiOverboughtM5Current);
      return;
   }

   g_rsiPeriodM15Current = MathMax(2, g_rsiPeriodM15Current);
   g_rsiOversoldM15Current = _ClampRsiOversoldValue(g_rsiOversoldM15Current, g_rsiOverboughtM15Current);
   g_rsiOverboughtM15Current = _ClampRsiOverboughtValue(g_rsiOverboughtM15Current, g_rsiOversoldM15Current);
   GlobalVariableSet(_SharedRsiPeriodKey(preset), g_rsiPeriodM15Current);
   GlobalVariableSet(_SharedRsiOversoldKey(preset), g_rsiOversoldM15Current);
   GlobalVariableSet(_SharedRsiOverboughtKey(preset), g_rsiOverboughtM15Current);
}

void _PersistCurrentPresetBandSettings()
{
   ENUM_BB_FILTER_PRESET preset = g_filterPresetCurrent;
   if(preset == BB_FILTER_PRESET_M5)
   {
      g_bandNearToleranceM5Current = MathMax(0, g_bandNearToleranceM5Current);
      g_bandMinPenetrationM5Current = MathMax(0, g_bandMinPenetrationM5Current);
      GlobalVariableSet(_SharedBandNearToleranceKey(preset), g_bandNearToleranceM5Current);
      GlobalVariableSet(_SharedBandPenetrationKey(preset), g_bandMinPenetrationM5Current);
      return;
   }

   g_bandNearToleranceM15Current = MathMax(0, g_bandNearToleranceM15Current);
   g_bandMinPenetrationM15Current = MathMax(0, g_bandMinPenetrationM15Current);
   GlobalVariableSet(_SharedBandNearToleranceKey(preset), g_bandNearToleranceM15Current);
   GlobalVariableSet(_SharedBandPenetrationKey(preset), g_bandMinPenetrationM15Current);
}

void _AdjustPresetRsiPeriod(int delta)
{
   if(g_filterPresetCurrent == BB_FILTER_PRESET_M5)
   {
      int nextM5 = MathMax(2, MathMin(50, g_rsiPeriodM5Current + delta));
      if(nextM5 == g_rsiPeriodM5Current)
      {
         _RefreshChartUi();
         return;
      }
      g_rsiPeriodM5Current = nextM5;
   }
   else
   {
      int nextM15 = MathMax(2, MathMin(50, g_rsiPeriodM15Current + delta));
      if(nextM15 == g_rsiPeriodM15Current)
      {
         _RefreshChartUi();
         return;
      }
      g_rsiPeriodM15Current = nextM15;
   }
   _PersistCurrentPresetRsiSettings();
   _ApplyFilterPreset(g_filterPresetCurrent);
   if(InpLogsDetalhados)
      Print("UI: RSI ", _FilterPresetName(g_filterPresetCurrent), " periodo=", g_rsiPeriodCurrent,
            " limites=", DoubleToString(g_rsiOversoldCurrent, 0), "/", DoubleToString(g_rsiOverboughtCurrent, 0));
   _BumpGlobalScoreRevision();
   _RebuildSignalVisuals();
   _BroadcastConfigRefresh();
}

void _AdjustPresetRsiOversold(double delta)
{
   if(g_filterPresetCurrent == BB_FILTER_PRESET_M5)
   {
      double nextM5 = _ClampRsiOversoldValue(g_rsiOversoldM5Current + delta, g_rsiOverboughtM5Current);
      if(MathAbs(nextM5 - g_rsiOversoldM5Current) <= 0.0001)
      {
         _RefreshChartUi();
         return;
      }
      g_rsiOversoldM5Current = nextM5;
   }
   else
   {
      double nextM15 = _ClampRsiOversoldValue(g_rsiOversoldM15Current + delta, g_rsiOverboughtM15Current);
      if(MathAbs(nextM15 - g_rsiOversoldM15Current) <= 0.0001)
      {
         _RefreshChartUi();
         return;
      }
      g_rsiOversoldM15Current = nextM15;
   }
   _PersistCurrentPresetRsiSettings();
   _ApplyFilterPreset(g_filterPresetCurrent);
   if(InpLogsDetalhados)
      Print("UI: RSI ", _FilterPresetName(g_filterPresetCurrent), " periodo=", g_rsiPeriodCurrent,
            " limites=", DoubleToString(g_rsiOversoldCurrent, 0), "/", DoubleToString(g_rsiOverboughtCurrent, 0));
   _BumpGlobalScoreRevision();
   _RebuildSignalVisuals();
   _BroadcastConfigRefresh();
}

void _AdjustPresetRsiOverbought(double delta)
{
   if(g_filterPresetCurrent == BB_FILTER_PRESET_M5)
   {
      double nextM5 = _ClampRsiOverboughtValue(g_rsiOverboughtM5Current + delta, g_rsiOversoldM5Current);
      if(MathAbs(nextM5 - g_rsiOverboughtM5Current) <= 0.0001)
      {
         _RefreshChartUi();
         return;
      }
      g_rsiOverboughtM5Current = nextM5;
   }
   else
   {
      double nextM15 = _ClampRsiOverboughtValue(g_rsiOverboughtM15Current + delta, g_rsiOversoldM15Current);
      if(MathAbs(nextM15 - g_rsiOverboughtM15Current) <= 0.0001)
      {
         _RefreshChartUi();
         return;
      }
      g_rsiOverboughtM15Current = nextM15;
   }
   _PersistCurrentPresetRsiSettings();
   _ApplyFilterPreset(g_filterPresetCurrent);
   if(InpLogsDetalhados)
      Print("UI: RSI ", _FilterPresetName(g_filterPresetCurrent), " periodo=", g_rsiPeriodCurrent,
            " limites=", DoubleToString(g_rsiOversoldCurrent, 0), "/", DoubleToString(g_rsiOverboughtCurrent, 0));
   _BumpGlobalScoreRevision();
   _RebuildSignalVisuals();
   _BroadcastConfigRefresh();
}

void _AdjustPresetBandNearTolerance(int delta)
{
   if(g_filterPresetCurrent == BB_FILTER_PRESET_M5)
   {
      int nextM5 = MathMax(0, MathMin(50, g_bandNearToleranceM5Current + delta));
      if(nextM5 == g_bandNearToleranceM5Current)
      {
         _RefreshChartUi();
         return;
      }
      g_bandNearToleranceM5Current = nextM5;
   }
   else
   {
      int nextM15 = MathMax(0, MathMin(50, g_bandNearToleranceM15Current + delta));
      if(nextM15 == g_bandNearToleranceM15Current)
      {
         _RefreshChartUi();
         return;
      }
      g_bandNearToleranceM15Current = nextM15;
   }
   _PersistCurrentPresetBandSettings();
   _ApplyFilterPreset(g_filterPresetCurrent);
   if(InpLogsDetalhados)
      Print("UI: Banda ", _FilterPresetName(g_filterPresetCurrent), " aprox=", g_bandNearToleranceCurrent,
            " pen=", g_bandMinPenetrationCurrent);
   _BumpGlobalScoreRevision();
   _RebuildSignalVisuals();
   _BroadcastConfigRefresh();
}

void _AdjustPresetBandPenetration(int delta)
{
   if(g_filterPresetCurrent == BB_FILTER_PRESET_M5)
   {
      int nextM5 = MathMax(0, MathMin(50, g_bandMinPenetrationM5Current + delta));
      if(nextM5 == g_bandMinPenetrationM5Current)
      {
         _RefreshChartUi();
         return;
      }
      g_bandMinPenetrationM5Current = nextM5;
   }
   else
   {
      int nextM15 = MathMax(0, MathMin(50, g_bandMinPenetrationM15Current + delta));
      if(nextM15 == g_bandMinPenetrationM15Current)
      {
         _RefreshChartUi();
         return;
      }
      g_bandMinPenetrationM15Current = nextM15;
   }
   _PersistCurrentPresetBandSettings();
   _ApplyFilterPreset(g_filterPresetCurrent);
   if(InpLogsDetalhados)
      Print("UI: Banda ", _FilterPresetName(g_filterPresetCurrent), " aprox=", g_bandNearToleranceCurrent,
            " pen=", g_bandMinPenetrationCurrent);
   _BumpGlobalScoreRevision();
   _RebuildSignalVisuals();
   _BroadcastConfigRefresh();
}

void _ToggleSkipUntilLossCycle()
{
   g_skipUntilLossMode++;
   if(g_skipUntilLossMode > BB_SKIP_MODE_WAIT_2_LOSSES)
      g_skipUntilLossMode = BB_SKIP_MODE_DISABLED;
   g_skipUntilLossMode = _NormalizeSkipLossMode(g_skipUntilLossMode);
   g_skipUntilLossEnabled = _IsSkipLossEnabled();
   GlobalVariableSet(_SharedSkipUntilLossEnabledKey(), double(g_skipUntilLossMode));
   _SetSkipCycleState(BB_SKIP_WAIT_LOSS);
   _ClearSharedSkipCyclePending();
   _ClearLocalSkipCyclePending();
   if(InpLogsDetalhados)
      Print("UI: skip loss = ", _SkipLossModeText(g_skipUntilLossMode),
            " | estado=", _SkipCycleStateLabel(_GetSkipCycleState()));
   _BumpGlobalScoreRevision();
   _RebuildSignalVisuals();
   _BroadcastConfigRefresh();
}

void _TogglePreClose()
{
   g_preCloseEnabled = !g_preCloseEnabled;
   GlobalVariableSet(_SharedPreCloseEnabledKey(), (g_preCloseEnabled ? 1.0 : 0.0));
   if(InpLogsDetalhados)
      Print("UI: pre-close = ", (g_preCloseEnabled ? "ON" : "OFF"),
            " | lead=", IntegerToString(MathMax(1, InpPreCloseSegundos)), "s");
   _BumpGlobalScoreRevision();
   _RebuildSignalVisuals();
   _BroadcastConfigRefresh();
}

void _ToggleSmartEntry()
{
   g_smartEntryEnabled = !g_smartEntryEnabled;
   GlobalVariableSet(_SharedSmartEntryEnabledKey(), (g_smartEntryEnabled ? 1.0 : 0.0));
   if(!g_smartEntryEnabled && g_smartEntryActive)
      _CancelSmartEntryPending("smart_entry_disabled", Bid);
   if(InpLogsDetalhados)
      Print("UI: entrada inteligente = ", (g_smartEntryEnabled ? "ON" : "OFF"),
            " | pips=", DoubleToString(g_smartEntryOffsetPips, 1),
            " | max_wait=", IntegerToString(MathMax(0, InpEntradaInteligenteMaxWaitSeg)), "s");
   _BumpGlobalScoreRevision();
   _RebuildSignalVisuals();
   _BroadcastConfigRefresh();
}

void _AdjustSmartEntryOffsetPips(double delta)
{
   double next = MathMax(0.0, MathMin(50.0, NormalizeDouble(g_smartEntryOffsetPips + delta, 1)));
   if(MathAbs(next - g_smartEntryOffsetPips) < 0.0000001)
   {
      _RefreshChartUi();
      return;
   }
   g_smartEntryOffsetPips = next;
   GlobalVariableSet(_SharedSmartEntryOffsetPipsKey(), g_smartEntryOffsetPips);
   if(g_smartEntryActive)
      g_smartEntryTargetPrice = _SmartEntryTargetPrice(g_smartEntryIsCall, g_smartEntryCandleOpen);
   if(InpLogsDetalhados)
      Print("UI: offset entrada inteligente = ", DoubleToString(g_smartEntryOffsetPips, 1), " pips");
   _BumpGlobalScoreRevision();
   _RebuildSignalVisuals();
   _BroadcastConfigRefresh();
}

void _ToggleSignalCooldown()
{
   g_enableSignalCooldown = !g_enableSignalCooldown;
   GlobalVariableSet(_SharedSignalCooldownEnabledKey(), (g_enableSignalCooldown ? 1.0 : 0.0));
   if(InpLogsDetalhados)
      Print("UI: cooldown entre sinais = ", (g_enableSignalCooldown ? "ON" : "OFF"),
            " | min=", IntegerToString(MathMax(0, InpMinutosEntreSinaisMesmoAtivo)));
   _BumpGlobalScoreRevision();
   _RebuildSignalVisuals();
   _BroadcastConfigRefresh();
}

void _ToggleNextCandleColorConfirm()
{
   g_nextCandleColorConfirmEnabled = !g_nextCandleColorConfirmEnabled;
   GlobalVariableSet(_SharedNextCandleColorConfirmEnabledKey(), (g_nextCandleColorConfirmEnabled ? 1.0 : 0.0));
   if(!g_nextCandleColorConfirmEnabled)
      _ClearNextCandleColorPending();
   if(InpLogsDetalhados)
      Print("UI: cor da proxima vela = ", (g_nextCandleColorConfirmEnabled ? "ON" : "OFF"));
   _BumpGlobalScoreRevision();
   _RebuildSignalVisuals();
   _BroadcastConfigRefresh();
}

void _AdjustTrendLookback(int delta)
{
   int next = MathMax(5, MathMin(300, g_trendSlopeLookbackCurrent + delta));
   if(next == g_trendSlopeLookbackCurrent)
   {
      _RefreshChartUi();
      return;
   }
   g_trendSlopeLookbackCurrent = next;
   GlobalVariableSet(_SharedTrendLookbackKey(), g_trendSlopeLookbackCurrent);
   if(InpLogsDetalhados)
      Print("UI: candles da tendencia = ", g_trendSlopeLookbackCurrent);
   _BumpGlobalScoreRevision();
   _RebuildSignalVisuals();
   _BroadcastConfigRefresh();
}

void _AdjustEmaSlowPeriod(int delta)
{
   int nextSlow = MathMax(2, MathMin(400, g_emaSlowPeriodCurrent + delta));
   if(nextSlow == g_emaSlowPeriodCurrent)
   {
      _RefreshChartUi();
      return;
   }
   g_emaSlowPeriodCurrent = nextSlow;
   GlobalVariableSet(_SharedEmaSlowPeriodKey(), g_emaSlowPeriodCurrent);
   if(InpLogsDetalhados)
      Print("UI: EMA tendencia = ", g_emaSlowPeriodCurrent);
   _BumpGlobalScoreRevision();
   _RebuildSignalVisuals();
   _BroadcastConfigRefresh();
}

void _DeleteObjectsByPrefix(string prefix)
{
   int total = ObjectsTotal();
   for(int i = total - 1; i >= 0; i--)
   {
      string name = ObjectName(i);
      if(StringFind(name, prefix) == 0)
         ObjectDelete(name);
   }
}

void _DeleteScoreUi()
{
   ObjectDelete(0, "BB_UI_SCORE_LOCAL_BOX");
   ObjectDelete(0, "BB_UI_SCORE_LOCAL_TITLE");
   ObjectDelete(0, "BB_UI_SCORE_LOCAL_L1");
   ObjectDelete(0, "BB_UI_SCORE_LOCAL_L2");
   ObjectDelete(0, "BB_UI_SCORE_GLOBAL_BOX");
   ObjectDelete(0, "BB_UI_SCORE_GLOBAL_TITLE");
   ObjectDelete(0, "BB_UI_SCORE_GLOBAL_L1");
   ObjectDelete(0, "BB_UI_SCORE_GLOBAL_L2");
   ObjectDelete(0, "BB_UI_SCORE_PATTERN_BOX");
   ObjectDelete(0, "BB_UI_SCORE_PATTERN_TITLE");
   ObjectDelete(0, "BB_UI_SCORE_PATTERN_EMPTY");
   for(int i = 0; i < BB_PATTERN_SCORE_COUNT; i++)
      ObjectDelete(0, "BB_UI_SCORE_PATTERN_L" + IntegerToString(i));
}

void _DeleteExtendedScoreUi()
{
   ObjectDelete(0, "BB_UI_SCORE_GLOBAL_BOX");
   ObjectDelete(0, "BB_UI_SCORE_GLOBAL_TITLE");
   ObjectDelete(0, "BB_UI_SCORE_GLOBAL_L1");
   ObjectDelete(0, "BB_UI_SCORE_GLOBAL_L2");
   ObjectDelete(0, "BB_UI_SCORE_PATTERN_BOX");
   ObjectDelete(0, "BB_UI_SCORE_PATTERN_TITLE");
   ObjectDelete(0, "BB_UI_SCORE_PATTERN_EMPTY");
   for(int i = 0; i < BB_PATTERN_SCORE_COUNT; i++)
      ObjectDelete(0, "BB_UI_SCORE_PATTERN_L" + IntegerToString(i));
}

void _RenderLocalScoreUi(int x, int scoreY)
{
   int panelW = MathMax(InpUiLarguraBotao + 55, 210);
   int panelH = 50;
   _CreateUiBox("BB_UI_SCORE_LOCAL_BOX", x - 4, scoreY - 2, panelW, panelH, C'20,20,20', clrDimGray);
   _CreateUiLabel("BB_UI_SCORE_LOCAL_TITLE", "Placar do ativo", x + 4, scoreY + 2, clrWhite, 9);
   _CreateUiLabel("BB_UI_SCORE_LOCAL_L1", _ScoreLine1(g_scoreWins, g_scoreLosses), x + 8, scoreY + 18, clrWhite, 9);
   _CreateUiLabel("BB_UI_SCORE_LOCAL_L2", _ScoreLine2(g_scoreDraws, g_scoreSignals), x + 8, scoreY + 32, clrGainsboro, 9);
}

void _RenderLocalScoreUiTopRight()
{
   int corner = 0; // coordenadas absolutas a partir do canto superior esquerdo
   int panelW = MathMax(InpUiLarguraBotao + 55, 210);
   int panelH = 50;
   int scoreX = _ScoreboardTopRightX(panelW);
   int scoreY = 10;
   _CreateUiBoxCorner("BB_UI_SCORE_LOCAL_BOX", scoreX - 4, scoreY - 2, panelW, panelH, C'20,20,20', clrDimGray, corner);
   _CreateUiLabelCorner("BB_UI_SCORE_LOCAL_TITLE", "Placar do ativo", scoreX + 4, scoreY + 2, clrWhite, 9, corner);
   _CreateUiLabelCorner("BB_UI_SCORE_LOCAL_L1", _ScoreLine1(g_scoreWins, g_scoreLosses), scoreX + 8, scoreY + 18, clrWhite, 9, corner);
   _CreateUiLabelCorner("BB_UI_SCORE_LOCAL_L2", _ScoreLine2(g_scoreDraws, g_scoreSignals), scoreX + 8, scoreY + 32, clrGainsboro, 9, corner);
}

void _RenderFullScoreUiTopRight()
{
   int corner = 0; // coordenadas absolutas a partir do canto superior esquerdo
   int panelW = MathMax(InpUiLarguraBotao + 55, 220);
   int panelH = 50;
   int scoreX = _ScoreboardTopRightX(panelW);
   int scoreY = 10;

   _CreateUiBoxCorner("BB_UI_SCORE_LOCAL_BOX", scoreX - 4, scoreY - 2, panelW, panelH, C'20,20,20', clrDimGray, corner);
   _CreateUiLabelCorner("BB_UI_SCORE_LOCAL_TITLE", "Placar do ativo", scoreX + 4, scoreY + 2, clrWhite, 9, corner);
   _CreateUiLabelCorner("BB_UI_SCORE_LOCAL_L1", _ScoreLine1(g_scoreWins, g_scoreLosses), scoreX + 8, scoreY + 18, clrWhite, 9, corner);
   _CreateUiLabelCorner("BB_UI_SCORE_LOCAL_L2", _ScoreLine2(g_scoreDraws, g_scoreSignals), scoreX + 8, scoreY + 32, clrGainsboro, 9, corner);

   int globalY = scoreY + panelH + 8;
   int gw = 0, gl = 0, gd = 0, gs = 0;
   _GetGlobalScores(gw, gl, gd, gs);
   _CreateUiBoxCorner("BB_UI_SCORE_GLOBAL_BOX", scoreX - 4, globalY - 2, panelW, panelH, C'20,20,20', clrDimGray, corner);
   _CreateUiLabelCorner("BB_UI_SCORE_GLOBAL_TITLE", "Placar geral abertos", scoreX + 4, globalY + 2, clrWhite, 9, corner);
   _CreateUiLabelCorner("BB_UI_SCORE_GLOBAL_L1", _ScoreLine1(gw, gl), scoreX + 8, globalY + 18, clrWhite, 9, corner);
   _CreateUiLabelCorner("BB_UI_SCORE_GLOBAL_L2", _GlobalScoreLine2(gw, gl, gd, gs), scoreX + 8, globalY + 32, clrGainsboro, 9, corner);

   int patternWins[BB_PATTERN_SCORE_COUNT];
   int patternLosses[BB_PATTERN_SCORE_COUNT];
   int patternDraws[BB_PATTERN_SCORE_COUNT];
   int patternSignals[BB_PATTERN_SCORE_COUNT];
   _GetGlobalPatternScores(patternWins, patternLosses, patternDraws, patternSignals);

   int patternGlobalY = globalY + panelH + 8;
   int patternPanelW = MathMax(panelW, 275);
   int patternScoreX = _ScoreboardTopRightX(patternPanelW);
   int visiblePatternLines = 0;
   for(int i = 0; i < BB_PATTERN_SCORE_COUNT; i++)
   {
      if(patternSignals[i] > 0)
         visiblePatternLines++;
   }
   int patternPanelH = 36 + MathMax(1, visiblePatternLines) * 14;
   _CreateUiBoxCorner("BB_UI_SCORE_PATTERN_BOX", patternScoreX - 4, patternGlobalY - 2, patternPanelW, patternPanelH, C'20,20,20', clrDimGray, corner);
   _CreateUiLabelCorner("BB_UI_SCORE_PATTERN_TITLE", "Placar geral por padrao", patternScoreX + 4, patternGlobalY + 2, clrWhite, 9, corner);

   int lineY = patternGlobalY + 18;
   int lineIndex = 0;
   ObjectDelete(0, "BB_UI_SCORE_PATTERN_EMPTY");
   for(int p = 0; p < BB_PATTERN_SCORE_COUNT; p++)
   {
      if(patternSignals[p] <= 0)
         continue;
      _CreateUiLabelCorner("BB_UI_SCORE_PATTERN_L" + IntegerToString(lineIndex),
         _PatternScoreLine(p, patternWins[p], patternLosses[p], patternDraws[p], patternSignals[p]),
         patternScoreX + 8,
         lineY,
         clrGainsboro,
         8,
         corner);
      lineY += 14;
      lineIndex++;
   }
   if(lineIndex == 0)
      _CreateUiLabelCorner("BB_UI_SCORE_PATTERN_EMPTY", "Aguardando sinais por padrao", patternScoreX + 8, lineY, clrSilver, 8, corner);
   for(int extra = lineIndex; extra < BB_PATTERN_SCORE_COUNT; extra++)
      ObjectDelete(0, "BB_UI_SCORE_PATTERN_L" + IntegerToString(extra));
}

void _DeleteMainControlUi()
{
   ObjectDelete(0, "BB_UI_TITLE");
   ObjectDelete(0, "BB_UI_MODE_TOUCH_ONLY");
   ObjectDelete(0, "BB_UI_MODE_TOUCH_RSI");
   ObjectDelete(0, "BB_UI_MODE_TOUCH_PATTERN");
   ObjectDelete(0, "BB_UI_MODE_TOUCH_RSI_PATTERN");
   ObjectDelete(0, "BB_UI_INFO");
   ObjectDelete(0, "BB_UI_TREND_BOX");
   ObjectDelete(0, "BB_UI_TREND_TOGGLE");
   ObjectDelete(0, "BB_UI_TREND");
   ObjectDelete(0, "BB_UI_TREND_LOOKBACK_LABEL");
   ObjectDelete(0, "BB_UI_TREND_LOOKBACK_DEC");
   ObjectDelete(0, "BB_UI_TREND_LOOKBACK_INC");
   ObjectDelete(0, "BB_UI_FILTER_PRESET");
   ObjectDelete(0, "BB_UI_FILTER_PRESET_M5");
   ObjectDelete(0, "BB_UI_FILTER_PRESET_M15");
   ObjectDelete(0, "BB_UI_RESET_DEFAULTS");
   ObjectDelete(0, "BB_UI_FILTER_INFO");
   ObjectDelete(0, "BB_UI_RSI_ACTIVE_INFO");
   ObjectDelete(0, "BB_UI_RSI_PERIOD_LABEL");
   ObjectDelete(0, "BB_UI_RSI_PERIOD_DEC");
   ObjectDelete(0, "BB_UI_RSI_PERIOD_INC");
   ObjectDelete(0, "BB_UI_RSI_OS_LABEL");
   ObjectDelete(0, "BB_UI_RSI_OS_DEC");
   ObjectDelete(0, "BB_UI_RSI_OS_INC");
   ObjectDelete(0, "BB_UI_RSI_OB_LABEL");
   ObjectDelete(0, "BB_UI_RSI_OB_DEC");
   ObjectDelete(0, "BB_UI_RSI_OB_INC");
   ObjectDelete(0, "BB_UI_BAND_ACTIVE_INFO");
   ObjectDelete(0, "BB_UI_BAND_NEAR_LABEL");
   ObjectDelete(0, "BB_UI_BAND_NEAR_DEC");
   ObjectDelete(0, "BB_UI_BAND_NEAR_INC");
   ObjectDelete(0, "BB_UI_BAND_PEN_LABEL");
   ObjectDelete(0, "BB_UI_BAND_PEN_DEC");
   ObjectDelete(0, "BB_UI_BAND_PEN_INC");
   ObjectDelete(0, "BB_UI_REQUIRE_CLOSE_IN_BAND_TOGGLE");
   ObjectDelete(0, "BB_UI_REQUIRE_CLOSE_IN_BAND_INFO");
   ObjectDelete(0, "BB_UI_SKIP_CYCLE_TOGGLE");
   ObjectDelete(0, "BB_UI_SKIP_STATUS_BOX");
   ObjectDelete(0, "BB_UI_SKIP_CYCLE_INFO");
   ObjectDelete(0, "BB_UI_SKIP_STATE");
   ObjectDelete(0, "BB_UI_SKIP_EVAL");
   ObjectDelete(0, "BB_UI_SKIP_ANALYSIS");
   ObjectDelete(0, "BB_UI_SKIP_LAST");
   ObjectDelete(0, "BB_UI_SESSION_BLOCK");
   ObjectDelete(0, "BB_UI_PRECLOSE_TOGGLE");
   ObjectDelete(0, "BB_UI_PRECLOSE_INFO");
   ObjectDelete(0, "BB_UI_SIGNAL_COOLDOWN_TOGGLE");
   ObjectDelete(0, "BB_UI_SIGNAL_COOLDOWN_INFO");
   ObjectDelete(0, "BB_UI_NEXT_CANDLE_COLOR_TOGGLE");
   ObjectDelete(0, "BB_UI_NEXT_CANDLE_COLOR_INFO");
   ObjectDelete(0, "BB_UI_PATTERNS_TITLE");
   ObjectDelete(0, "BB_UI_PAT_BULL_ENG");
   ObjectDelete(0, "BB_UI_PAT_BEAR_ENG");
   ObjectDelete(0, "BB_UI_PAT_HARAMI_ALTA");
   ObjectDelete(0, "BB_UI_PAT_HARAMI_BAIXA");
   ObjectDelete(0, "BB_UI_PAT_HAMMER");
   ObjectDelete(0, "BB_UI_PAT_STAR");
   ObjectDelete(0, "BB_UI_PAT_DOJI");
   ObjectDelete(0, "BB_UI_PAT_PIERCING");
   ObjectDelete(0, "BB_UI_PAT_DARK");
   ObjectDelete(0, "BB_UI_PAT_MORNING");
   ObjectDelete(0, "BB_UI_PAT_EVENING");
}

void _ResetLocalScores()
{
   g_scoreWins = 0;
   g_scoreLosses = 0;
   g_scoreDraws = 0;
   g_scoreSignals = 0;
   ArrayResize(g_backtestDateKeys, 0);
   ArrayResize(g_backtestDateWins, 0);
   ArrayResize(g_backtestDateLosses, 0);
   ArrayResize(g_backtestDateDraws, 0);
   ArrayResize(g_backtestYearKeys, 0);
   ArrayResize(g_backtestYearWins, 0);
   ArrayResize(g_backtestYearLosses, 0);
   ArrayResize(g_backtestYearDraws, 0);
   g_backtestFirstResultTs = 0;
   g_backtestLastResultTs = 0;
   for(int i = 0; i < BB_PATTERN_SCORE_COUNT; i++)
   {
      g_patternWins[i] = 0;
      g_patternLosses[i] = 0;
      g_patternDraws[i] = 0;
      g_patternSignals[i] = 0;
   }
}

bool _ShouldWriteBacktestReport()
{
   return(IsTesting() && InpSalvarRelatorioBacktestTxt);
}

void _BacktestAccumulateBucket(string &keys[], int &wins[], int &losses[], int &draws[], string bucketKey, string resultNorm)
{
   if(StringLen(bucketKey) == 0) return;
   int idx = ArraySize(keys);
   for(int i = 0; i < idx; i++)
   {
      if(keys[i] == bucketKey)
      {
         idx = i;
         break;
      }
   }
   if(idx >= ArraySize(keys))
   {
      ArrayResize(keys, idx + 1);
      ArrayResize(wins, idx + 1);
      ArrayResize(losses, idx + 1);
      ArrayResize(draws, idx + 1);
      keys[idx] = bucketKey;
      wins[idx] = 0;
      losses[idx] = 0;
      draws[idx] = 0;
   }
   if(resultNorm == "win") wins[idx]++;
   else if(resultNorm == "loss") losses[idx]++;
   else if(resultNorm == "draw") draws[idx]++;
}

void _BacktestRegisterResult(string resultValue, datetime resultTs)
{
   if(!_ShouldWriteBacktestReport()) return;
   string resultNorm = _ToLower(StringTrimLeft(StringTrimRight(resultValue)));
   if(resultNorm != "win" && resultNorm != "loss" && resultNorm != "draw") return;
   if(resultTs <= 0) return;

   if(g_backtestFirstResultTs <= 0 || resultTs < g_backtestFirstResultTs)
      g_backtestFirstResultTs = resultTs;
   if(resultTs > g_backtestLastResultTs)
      g_backtestLastResultTs = resultTs;

   string dateKey = TimeToString(resultTs, TIME_DATE);
   string yearKey = IntegerToString(TimeYear(resultTs));
   _BacktestAccumulateBucket(g_backtestDateKeys, g_backtestDateWins, g_backtestDateLosses, g_backtestDateDraws, dateKey, resultNorm);
   _BacktestAccumulateBucket(g_backtestYearKeys, g_backtestYearWins, g_backtestYearLosses, g_backtestYearDraws, yearKey, resultNorm);
}

string _BacktestReportSafeName(string value)
{
   string out = value;
   StringReplace(out, "/", "_");
   StringReplace(out, "\\", "_");
   StringReplace(out, ":", "_");
   StringReplace(out, "*", "_");
   StringReplace(out, "?", "_");
   StringReplace(out, "\"", "_");
   StringReplace(out, "<", "_");
   StringReplace(out, ">", "_");
   StringReplace(out, "|", "_");
   StringReplace(out, " ", "_");
   return(out);
}

string _BacktestReportFileName()
{
   string sym = _BacktestReportSafeName(_Symbol);
   string tf = _BacktestReportSafeName(_GetTimeframeString());
   string started = (g_backtestFirstResultTs > 0 ? TimeToString(g_backtestFirstResultTs, TIME_DATE) : "sem_dados");
   started = _BacktestReportSafeName(started);
   return("bb_backtest_report_" + sym + "_" + tf + "_" + started + ".txt");
}

void _WriteBacktestReportTxt()
{
   if(!_ShouldWriteBacktestReport()) return;
   if(g_scoreSignals <= 0) return;

   string fileName = _BacktestReportFileName();
   int handle = FileOpen(fileName, FILE_WRITE | FILE_TXT | FILE_ANSI);
   if(handle == INVALID_HANDLE)
   {
      Print("Backtest relatorio: falha ao abrir arquivo ", fileName, " erro=", IntegerToString(GetLastError()));
      return;
   }

   string firstDate = (g_backtestFirstResultTs > 0 ? TimeToString(g_backtestFirstResultTs, TIME_DATE) : "-");
   string lastDate = (g_backtestLastResultTs > 0 ? TimeToString(g_backtestLastResultTs, TIME_DATE) : "-");
   FileWrite(handle, "RELATORIO DE BACKTEST - BOLLINGER CANDLES BRIDGE");
   FileWrite(handle, "Ativo: " + _Symbol);
   FileWrite(handle, "Timeframe: " + _GetTimeframeString());
   FileWrite(handle, "Fonte: " + _ResolveSignalFonte(""));
   FileWrite(handle, "Modo do sinal: " + _SignalModeName(g_signalModeCurrent));
   FileWrite(handle, "Inverter sinal: " + string(g_invertSignalDirection ? "ON" : "OFF"));
   FileWrite(handle, "Skip loss: " + _SkipLossModeText(g_skipUntilLossMode));
   FileWrite(handle, "Periodo analisado: " + firstDate + " ate " + lastDate);
   FileWrite(handle, "");
   FileWrite(handle, "RESUMO GERAL");
   FileWrite(handle, "Wins: " + IntegerToString(g_scoreWins));
   FileWrite(handle, "Losses: " + IntegerToString(g_scoreLosses));
   FileWrite(handle, "Draws: " + IntegerToString(g_scoreDraws));
   FileWrite(handle, "Sinais: " + IntegerToString(g_scoreSignals));
   FileWrite(handle, "Assertividade: " + _HitRateText(g_scoreWins, g_scoreLosses));
   FileWrite(handle, "");
   FileWrite(handle, "POR ANO");
   FileWrite(handle, "Ano | Ativo | Wins | Losses | Draws | Sinais | Hit");
   for(int y = 0; y < ArraySize(g_backtestYearKeys); y++)
   {
      int yearSignals = g_backtestYearWins[y] + g_backtestYearLosses[y] + g_backtestYearDraws[y];
      FileWrite(
         handle,
         g_backtestYearKeys[y] +
         " | " + _Symbol +
         " | " + IntegerToString(g_backtestYearWins[y]) +
         " | " + IntegerToString(g_backtestYearLosses[y]) +
         " | " + IntegerToString(g_backtestYearDraws[y]) +
         " | " + IntegerToString(yearSignals) +
         " | " + _HitRateText(g_backtestYearWins[y], g_backtestYearLosses[y])
      );
   }
   FileWrite(handle, "");
   FileWrite(handle, "POR DATA");
   FileWrite(handle, "Data | Ativo | Wins | Losses | Draws | Sinais | Hit");
   for(int d = 0; d < ArraySize(g_backtestDateKeys); d++)
   {
      int daySignals = g_backtestDateWins[d] + g_backtestDateLosses[d] + g_backtestDateDraws[d];
      FileWrite(
         handle,
         g_backtestDateKeys[d] +
         " | " + _Symbol +
         " | " + IntegerToString(g_backtestDateWins[d]) +
         " | " + IntegerToString(g_backtestDateLosses[d]) +
         " | " + IntegerToString(g_backtestDateDraws[d]) +
         " | " + IntegerToString(daySignals) +
         " | " + _HitRateText(g_backtestDateWins[d], g_backtestDateLosses[d])
      );
   }
   FileClose(handle);
   Print("Backtest relatorio salvo em tester/files: ", fileName);
}

int _PatternScoreIndex(string pattern)
{
   string p = _ToLower(StringTrimLeft(StringTrimRight(pattern)));
   if(p == "touch") return(12);
   if(p == "bullish_engulfing") return(0);
   if(p == "bearish_engulfing") return(1);
   if(p == "hammer") return(2);
   if(p == "shooting_star") return(3);
   if(p == "doji") return(4);
   if(p == "piercing_line") return(5);
   if(p == "dark_cloud_cover") return(6);
   if(p == "morning_star") return(7);
   if(p == "evening_star") return(8);
   if(p == "harami_alta") return(10);
   if(p == "harami_baixa") return(11);
   if(p == "rsi") return(9);
   return(-1);
}

string _PatternScoreLabel(int patternIndex)
{
   if(patternIndex == 12) return("Toque");
   if(patternIndex == 0) return("Engolfo alta");
   if(patternIndex == 1) return("Engolfo baixa");
   if(patternIndex == 2) return("Martelo");
   if(patternIndex == 3) return("Estrela cadente");
   if(patternIndex == 4) return("Doji");
   if(patternIndex == 5) return("Piercing line");
   if(patternIndex == 6) return("Dark cloud");
   if(patternIndex == 7) return("Morning star");
   if(patternIndex == 8) return("Evening star");
   if(patternIndex == 9) return("RSI");
   if(patternIndex == 10) return("Harami alta");
   if(patternIndex == 11) return("Harami baixa");
   return("Padrao");
}

string _PatternScoreLine(int patternIndex, int wins, int losses, int draws, int signals)
{
   string line = _PatternScoreLabel(patternIndex) + ": " + IntegerToString(wins) + "x" + IntegerToString(losses) + " " + _HitRateText(wins, losses);
   if(draws > 0)
      line += " d:" + IntegerToString(draws);
   if(signals > (wins + losses + draws))
      line += " s:" + IntegerToString(signals);
   return(line);
}

void _ApplyResultToPatternScores(string pattern, string resultValue)
{
   int patternIndex = _PatternScoreIndex(pattern);
   if(patternIndex < 0 || patternIndex >= BB_PATTERN_SCORE_COUNT) return;

   string resultNorm = _ToLower(StringTrimLeft(StringTrimRight(resultValue)));
   if(resultNorm != "win" && resultNorm != "loss" && resultNorm != "draw") return;

   g_patternSignals[patternIndex]++;
   if(resultNorm == "win") g_patternWins[patternIndex]++;
   else if(resultNorm == "loss") g_patternLosses[patternIndex]++;
   else g_patternDraws[patternIndex]++;
}

void _ApplyResultToLocalScores(string resultValue, string pattern, datetime resultTs = 0)
{
   string resultNorm = _ToLower(StringTrimLeft(StringTrimRight(resultValue)));
   if(resultNorm != "win" && resultNorm != "loss" && resultNorm != "draw") return;
   g_scoreSignals++;
   if(resultNorm == "win") g_scoreWins++;
   else if(resultNorm == "loss") g_scoreLosses++;
   else g_scoreDraws++;
   _BacktestRegisterResult(resultNorm, resultTs);
   _ApplyResultToPatternScores(pattern, resultValue);
}

string _ApplyInversionToResult(string resultValue)
{
   string resultNorm = _ToLower(StringTrimLeft(StringTrimRight(resultValue)));
   if(!g_invertSignalDirection) return(resultNorm);
   if(resultNorm == "win") return("loss");
   if(resultNorm == "loss") return("win");
   return(resultNorm);
}

void _ApplyHistoricalResultToLocalScores(string resultValue, string pattern, datetime resultTs = 0)
{
   _ApplyResultToLocalScores(_ApplyInversionToResult(resultValue), pattern, resultTs);
}

string _ScoreLine1(int wins, int losses)
{
   return("Wins: " + IntegerToString(wins) + "   Losses: " + IntegerToString(losses));
}

string _ScoreLine2(int draws, int signals)
{
   return("Draws: " + IntegerToString(draws) + "   Sinais: " + IntegerToString(signals));
}

string _GlobalScoreLine2(int wins, int losses, int draws, int signals)
{
   return("Draws: " + IntegerToString(draws) +
          "   Hit: " + _HitRateText(wins, losses) +
          "   Sinais: " + IntegerToString(signals));
}

string _HitRateText(int wins, int losses)
{
   int decided = wins + losses;
   if(decided <= 0) return("0.0%");
   double rate = (100.0 * wins) / decided;
   return(DoubleToString(rate, 1) + "%");
}

string _ChartScorePrefix()
{
   return(StringFormat("BB_SCORE_%I64d", ChartID()));
}

string _GlobalScoreRevisionKey()
{
   return("BB_SCORE_CONFIG_REV_MQ4");
}

int _CurrentGlobalScoreRevision()
{
   string key = _GlobalScoreRevisionKey();
   if(!GlobalVariableCheck(key))
   {
      GlobalVariableSet(key, 1.0);
      return(1);
   }
   int revision = (int)MathRound(GlobalVariableGet(key));
   if(revision < 1)
   {
      revision = 1;
      GlobalVariableSet(key, double(revision));
   }
   return(revision);
}

void _BumpGlobalScoreRevision()
{
   int nextRevision = _CurrentGlobalScoreRevision() + 1;
   GlobalVariableSet(_GlobalScoreRevisionKey(), double(nextRevision));
}

string _ChartScoreKey(string suffix)
{
   return(_ChartScorePrefix() + "_" + suffix);
}

long _ChartIdFromScorePrefix(string prefix)
{
   string base = "BB_SCORE_";
   if(StringFind(prefix, base) != 0)
      return(0);

   string chartIdText = StringSubstr(prefix, StringLen(base));
   if(StringLen(chartIdText) <= 0)
      return(0);

   return((long)StringToInteger(chartIdText));
}

void _BroadcastScoreboardRefresh()
{
   long chartId = ChartFirst();
   while(chartId >= 0)
   {
      EventChartCustom(chartId, BB_EVENT_FORCE_SCORE_REFRESH, 0, 0.0, "BB_FORCE_SCORE_REFRESH");
      chartId = ChartNext(chartId);
   }
}

void _BroadcastConfigRefresh()
{
   long chartId = ChartFirst();
   while(chartId >= 0)
   {
      EventChartCustom(chartId, BB_EVENT_FORCE_CONFIG_REFRESH, 0, 0.0, "BB_FORCE_CONFIG_REFRESH");
      chartId = ChartNext(chartId);
   }
}

void _SyncGlobalScoreboard()
{
   GlobalVariableSet(_ChartScoreKey("REV"), double(_CurrentGlobalScoreRevision()));
   GlobalVariableSet(_ChartScoreKey("ACTIVE"), TimeCurrent() > 0 ? double(TimeCurrent()) : double(GetTickCount()));
   GlobalVariableSet(_ChartScoreKey("W"), g_scoreWins);
   GlobalVariableSet(_ChartScoreKey("L"), g_scoreLosses);
   GlobalVariableSet(_ChartScoreKey("D"), g_scoreDraws);
   GlobalVariableSet(_ChartScoreKey("S"), g_scoreSignals);
   for(int i = 0; i < BB_PATTERN_SCORE_COUNT; i++)
   {
      GlobalVariableSet(_ChartScoreKey("PW_" + IntegerToString(i)), g_patternWins[i]);
      GlobalVariableSet(_ChartScoreKey("PL_" + IntegerToString(i)), g_patternLosses[i]);
      GlobalVariableSet(_ChartScoreKey("PD_" + IntegerToString(i)), g_patternDraws[i]);
      GlobalVariableSet(_ChartScoreKey("PS_" + IntegerToString(i)), g_patternSignals[i]);
   }
}

void _DeleteGlobalScoreboard()
{
   GlobalVariableDel(_ChartScoreKey("REV"));
   GlobalVariableDel(_ChartScoreKey("ACTIVE"));
   GlobalVariableDel(_ChartScoreKey("W"));
   GlobalVariableDel(_ChartScoreKey("L"));
   GlobalVariableDel(_ChartScoreKey("D"));
   GlobalVariableDel(_ChartScoreKey("S"));
   for(int i = 0; i < BB_PATTERN_SCORE_COUNT; i++)
   {
      GlobalVariableDel(_ChartScoreKey("PW_" + IntegerToString(i)));
      GlobalVariableDel(_ChartScoreKey("PL_" + IntegerToString(i)));
      GlobalVariableDel(_ChartScoreKey("PD_" + IntegerToString(i)));
      GlobalVariableDel(_ChartScoreKey("PS_" + IntegerToString(i)));
   }
}

void _GetGlobalScores(int &wins, int &losses, int &draws, int &signals)
{
   wins = 0;
   losses = 0;
   draws = 0;
   signals = 0;
   int currentRevision = _CurrentGlobalScoreRevision();
   int total = GlobalVariablesTotal();
   datetime nowTs = TimeCurrent();
   double nowFallback = double(GetTickCount());
   for(int i = 0; i < total; i++)
   {
      string name = GlobalVariableName(i);
      if(StringFind(name, "BB_SCORE_") != 0) continue;
      if(StringFind(name, "_ACTIVE") < 0) continue;
      double activeAt = GlobalVariableGet(name);
      if((nowTs > 0 && activeAt > 0.0 && (double)nowTs - activeAt > 180.0) ||
         (nowTs <= 0 && nowFallback - activeAt > 180000.0))
         continue;
      string prefix = StringSubstr(name, 0, StringLen(name) - StringLen("_ACTIVE"));
      long chartId = _ChartIdFromScorePrefix(prefix);
      if(chartId <= 0 || !_ChartIdIsOpen(chartId))
         continue;
      if((int)MathRound(GlobalVariableGet(prefix + "_REV")) != currentRevision)
         continue;
      wins += (int)GlobalVariableGet(prefix + "_W");
      losses += (int)GlobalVariableGet(prefix + "_L");
      draws += (int)GlobalVariableGet(prefix + "_D");
      signals += (int)GlobalVariableGet(prefix + "_S");
   }
}

void _GetGlobalPatternScores(int &wins[], int &losses[], int &draws[], int &signals[])
{
   ArrayInitialize(wins, 0);
   ArrayInitialize(losses, 0);
   ArrayInitialize(draws, 0);
   ArrayInitialize(signals, 0);

   int currentRevision = _CurrentGlobalScoreRevision();
   int total = GlobalVariablesTotal();
   datetime nowTs = TimeCurrent();
   double nowFallback = double(GetTickCount());
   for(int i = 0; i < total; i++)
   {
      string name = GlobalVariableName(i);
      if(StringFind(name, "BB_SCORE_") != 0) continue;
      if(StringFind(name, "_ACTIVE") < 0) continue;
      double activeAt = GlobalVariableGet(name);
      if((nowTs > 0 && activeAt > 0.0 && (double)nowTs - activeAt > 180.0) ||
         (nowTs <= 0 && nowFallback - activeAt > 180000.0))
         continue;

      string prefix = StringSubstr(name, 0, StringLen(name) - StringLen("_ACTIVE"));
      long chartId = _ChartIdFromScorePrefix(prefix);
      if(chartId <= 0 || !_ChartIdIsOpen(chartId))
         continue;
      if((int)MathRound(GlobalVariableGet(prefix + "_REV")) != currentRevision)
         continue;
      for(int p = 0; p < BB_PATTERN_SCORE_COUNT; p++)
      {
         wins[p] += (int)GlobalVariableGet(prefix + "_PW_" + IntegerToString(p));
         losses[p] += (int)GlobalVariableGet(prefix + "_PL_" + IntegerToString(p));
         draws[p] += (int)GlobalVariableGet(prefix + "_PD_" + IntegerToString(p));
         signals[p] += (int)GlobalVariableGet(prefix + "_PS_" + IntegerToString(p));
      }
   }
}

void _DrawSignalArrow(string direction, datetime barTime, double anchorPrice)
{
   if(!InpDesenharSetasSinal || barTime <= 0 || anchorPrice <= 0.0) return;

   string dir = _NormalizeDirection(direction);
   string name = "BB_SIG_" + IntegerToString((int)barTime) + "_" + dir;
   if(ObjectFind(0, name) < 0)
      ObjectCreate(0, name, OBJ_ARROW, 0, barTime, anchorPrice);

   double offset = MathMax(0, InpOffsetSetaPontos) * Point;
   double price = anchorPrice;
   int code = InpCodigoSetaCall;
   color c = InpCorSetaCompra;
   if(dir == "call")
      price = anchorPrice - offset;
   else
   {
      price = anchorPrice + offset;
      code = InpCodigoSetaPut;
      c = InpCorSetaVenda;
   }

   ObjectMove(0, name, 0, barTime, price);
   ObjectSetInteger(0, name, OBJPROP_ARROWCODE, code);
   ObjectSetInteger(0, name, OBJPROP_COLOR, c);
   ObjectSetInteger(0, name, OBJPROP_WIDTH, 1);
   ObjectSetInteger(0, name, OBJPROP_HIDDEN, false);
   ObjectSetInteger(0, name, OBJPROP_SELECTABLE, false);
   ObjectSetInteger(0, name, OBJPROP_SELECTED, false);
}

void _DrawPatternLabel(string direction, string pattern, datetime barTime, double anchorPrice)
{
   if(!InpDesenharLabelPadrao || barTime <= 0 || anchorPrice <= 0.0) return;

   string dir = _NormalizeDirection(direction);
   string pat = _PatternShortLabel(pattern);
   string name = "BB_PAT_" + IntegerToString((int)barTime) + "_" + dir;
   if(ObjectFind(0, name) < 0)
      ObjectCreate(0, name, OBJ_TEXT, 0, barTime, anchorPrice);

   double offset = MathMax(0, InpOffsetLabelPadraoPontos) * Point;
   double price = (dir == "call" ? anchorPrice - offset : anchorPrice + offset);
   color c = _PatternColor(pattern, dir);

   ObjectMove(0, name, 0, barTime, price);
   ObjectSetText(name, pat, 8, "Arial", c);
   ObjectSetInteger(0, name, OBJPROP_HIDDEN, false);
   ObjectSetInteger(0, name, OBJPROP_SELECTABLE, false);
   ObjectSetInteger(0, name, OBJPROP_SELECTED, false);
}

void _DrawPatternStageLabel(string prefix, string direction, string text, datetime barTime, double anchorPrice, color textColor, int extraOffsetPoints)
{
   if(!InpDesenharLabelPadrao || barTime <= 0 || anchorPrice <= 0.0 || StringLen(text) <= 0) return;

   string dir = _NormalizeDirection(direction);
   string name = prefix + IntegerToString((int)barTime) + "_" + dir;
   if(ObjectFind(0, name) < 0)
      ObjectCreate(0, name, OBJ_TEXT, 0, barTime, anchorPrice);

   double offset = MathMax(0, InpOffsetLabelPadraoPontos + extraOffsetPoints) * Point;
   double price = (dir == "call" ? anchorPrice - offset : anchorPrice + offset);
   ObjectMove(0, name, 0, barTime, price);
   ObjectSetText(name, text, 8, "Arial", textColor);
   ObjectSetInteger(0, name, OBJPROP_HIDDEN, false);
   ObjectSetInteger(0, name, OBJPROP_SELECTABLE, false);
   ObjectSetInteger(0, name, OBJPROP_SELECTED, false);
}

void _DrawNextCandleColorConfirmationLabel(string direction, datetime barTime, double anchorPrice)
{
   _DrawPatternStageLabel("BB_PAT_CONFIRM_", direction, "CONFIRMACAO", barTime, anchorPrice, clrGold, 12);
}

void _DrawNextCandleColorFlow(string direction,
                              string pattern,
                              datetime patternBarTime,
                              double patternAnchorPrice,
                              datetime confirmationBarTime,
                              double confirmationAnchorPrice,
                              datetime entryBarTime,
                              double entryAnchorPrice)
{
   string dir = _ResolveOperationalDirection(direction);
   int patternShift = iBarShift(_Symbol, _Period, patternBarTime, true);
   if(patternShift >= 0 && patternShift < Bars)
      patternAnchorPrice = (dir == "call" ? Low[patternShift] : High[patternShift]);
   int confirmShift = iBarShift(_Symbol, _Period, confirmationBarTime, true);
   if(confirmShift >= 0 && confirmShift < Bars)
      confirmationAnchorPrice = (dir == "call" ? Low[confirmShift] : High[confirmShift]);
   int entryShift = iBarShift(_Symbol, _Period, entryBarTime, true);
   if(entryShift >= 0 && entryShift < Bars)
      entryAnchorPrice = (dir == "call" ? Low[entryShift] : High[entryShift]);
   _DrawPatternStageLabel("BB_PAT_PATTERN_", dir, _PatternShortLabel(pattern), patternBarTime, patternAnchorPrice, _PatternColor(pattern, dir), 0);
   _DrawNextCandleColorConfirmationLabel(dir, confirmationBarTime, confirmationAnchorPrice);
   _DrawSignalArrow(dir, entryBarTime, entryAnchorPrice);
}

void _DrawTouchMarker(bool isLowerBand, datetime barTime, double anchorPrice)
{
   if(!InpDesenharMarcadoresToque || barTime <= 0 || anchorPrice <= 0.0) return;

   string name = "BB_TOUCH_" + IntegerToString((int)barTime) + (isLowerBand ? "_LOWER" : "_UPPER");
   if(ObjectFind(0, name) < 0)
      ObjectCreate(0, name, OBJ_ARROW, 0, barTime, anchorPrice);

   double offset = MathMax(0, InpOffsetMarcadorToquePontos) * Point;
   double price = (isLowerBand ? anchorPrice - offset : anchorPrice + offset);
   ObjectMove(0, name, 0, barTime, price);
   ObjectSetInteger(0, name, OBJPROP_ARROWCODE, (isLowerBand ? InpCodigoToqueInferior : InpCodigoToqueSuperior));
   ObjectSetInteger(0, name, OBJPROP_COLOR, (isLowerBand ? InpCorToqueInferior : InpCorToqueSuperior));
   ObjectSetInteger(0, name, OBJPROP_WIDTH, 1);
   ObjectSetInteger(0, name, OBJPROP_HIDDEN, false);
   ObjectSetInteger(0, name, OBJPROP_SELECTABLE, false);
   ObjectSetInteger(0, name, OBJPROP_SELECTED, false);
}

string _PatternShortLabel(string pattern)
{
   string p = _ToLower(StringTrimLeft(StringTrimRight(pattern)));
   if(p == "rsi") return("RSI");
   if(p == "bullish_engulfing") return("ENGOLFO ALTA");
   if(p == "bearish_engulfing") return("ENGOLFO BAIXA");
   if(p == "harami_alta") return("HARAMI ALTA");
   if(p == "harami_baixa") return("HARAMI BAIXA");
   if(p == "hammer") return("MARTELO");
   if(p == "shooting_star") return("ESTRELA CADENTE");
   if(p == "doji") return("DOJI");
   if(p == "piercing_line") return("LINHA DE PERFURACAO");
   if(p == "dark_cloud_cover") return("NUVEM NEGRA");
   if(p == "morning_star") return("ESTRELA DA MANHA");
   if(p == "evening_star") return("ESTRELA DA NOITE");
   return(p);
}

color _PatternColor(string pattern, string direction)
{
   string p = _ToLower(StringTrimLeft(StringTrimRight(pattern)));
   if(p == "rsi") return(clrWhite);
   if(p == "hammer") return(clrLimeGreen);
   if(p == "shooting_star") return(clrOrangeRed);
   if(p == "bullish_engulfing") return(clrDeepSkyBlue);
   if(p == "bearish_engulfing") return(clrMagenta);
   if(p == "harami_alta") return(clrMediumSpringGreen);
   if(p == "harami_baixa") return(clrLightCoral);
   if(p == "doji") return(clrGold);
   if(p == "piercing_line") return(clrTurquoise);
   if(p == "dark_cloud_cover") return(clrIndianRed);
   if(p == "morning_star") return(clrSpringGreen);
   if(p == "evening_star") return(clrSalmon);
   return(_NormalizeDirection(direction) == "call" ? InpCorSetaCompra : InpCorSetaVenda);
}

int _SignalCooldownSeconds()
{
   return(MathMax(0, InpMinutosEntreSinaisMesmoAtivo) * 60);
}

string _SignalCooldownKey()
{
   string sym = _Symbol;
   StringToUpper(sym);
   StringReplace(sym, ".", "_");
   StringReplace(sym, "#", "_");
   StringReplace(sym, " ", "_");
   return("BB_SIGNAL_COOLDOWN_" + sym);
}

bool _PassesSignalCooldownAt(datetime signalBarTime, datetime lastSignalBarTime)
{
   if(!g_enableSignalCooldown)
      return(true);
   int cooldownSeconds = _SignalCooldownSeconds();
   if(cooldownSeconds <= 0 || signalBarTime <= 0 || lastSignalBarTime <= 0)
      return(true);
   return((signalBarTime - lastSignalBarTime) >= cooldownSeconds);
}

bool _CanEmitLiveSignal(datetime signalBarTime, string direction, string pattern)
{
   datetime checkTs = (signalBarTime > 0 ? signalBarTime : TimeCurrent());
   datetime lastTs = 0;
   string key = _SignalCooldownKey();
   if(GlobalVariableCheck(key))
      lastTs = (datetime)MathRound(GlobalVariableGet(key));
   if(_PassesSignalCooldownAt(checkTs, lastTs))
      return(true);
   if(InpLogsDetalhados)
      Print("Cooldown: sinal ignorado no ativo. sym=", _Symbol,
            " dir=", direction,
            " pattern=", pattern,
            " atual=", TimeToString(checkTs, TIME_DATE|TIME_MINUTES),
            " ultimo=", TimeToString(lastTs, TIME_DATE|TIME_MINUTES),
            " min=", InpMinutosEntreSinaisMesmoAtivo);
   return(false);
}

void _RememberLiveSignalCooldown(datetime signalBarTime)
{
   datetime storeTs = (signalBarTime > 0 ? signalBarTime : TimeCurrent());
   if(storeTs <= 0) return;
   GlobalVariableSet(_SignalCooldownKey(), double(storeTs));
}

bool _AcceptHistoricalSignalByCooldown(datetime signalBarTime, datetime &lastAcceptedSignalTime)
{
   if(!_PassesSignalCooldownAt(signalBarTime, lastAcceptedSignalTime))
      return(false);
   if(signalBarTime > 0)
      lastAcceptedSignalTime = signalBarTime;
   return(true);
}

bool _HandleSkipCycleCandidate(string direction, string pattern, double bandPrice, datetime touchBarTime, datetime signalBarTime)
{
   if(!g_skipUntilLossEnabled) return(false);
   if(g_skipPendingActive)
   {
      if(InpLogsDetalhados)
         Print("Skip loss: sinal ignorado durante avaliacao pendente. sym=", _Symbol, " dir=", direction, " pattern=", pattern);
      return(true);
   }

   string dir = _ResolveOperationalDirection(direction);
   if(!_CanEmitLiveSignal(signalBarTime, dir, pattern))
      return(true);
   if(_IsSessionOpenBlocked(TimeCurrent(), "skip_cycle"))
      return(true);
   string tf = _GetTimeframeString();
   string fonte = _ResolveSignalFonte("");
   datetime signalTs = TimeCurrent();
   string levelId = "bb_" + pattern;
   string signalKey = _BuildSignalKey(_Symbol, dir, tf, signalTs, levelId, -1, bandPrice);
   double entryPrice = _EntryPriceForDirection(dir);
   if(entryPrice <= 0.0) return(false);

   int state = _GetSkipCycleState();
   bool sendNow = _ShouldSendSkipCycleSignal(state);
   if(sendNow)
   {
      _TriggerSignal(direction, pattern, bandPrice, touchBarTime);
      if(!g_pendingActive) return(false);
      _StartSkipCyclePending(true, g_pendingIsCall, g_pendingEntryPrice, g_pendingEntryBarTime, g_pendingSignalTs, g_pendingSignalKey, g_pendingSignalTf, g_pendingFonte, g_pendingPattern);
      if(InpLogsDetalhados)
         Print("Skip loss: sinal real liberado. sym=", _Symbol, " dir=", dir, " pattern=", pattern);
      return(true);
   }

   _StartSkipCyclePending(false, (dir == "call"), entryPrice, Time[0], signalTs, signalKey, tf, fonte, pattern);
   if(InpLogsDetalhados)
      Print("Skip loss: sinal virtual ignorado aguardando LOSS. sym=", _Symbol, " dir=", dir, " pattern=", pattern);
   return(true);
}

void _ClearNextCandleColorPending()
{
   g_nextCandleColorPendingActive = false;
   g_nextCandleColorPendingIsCall = false;
   g_nextCandleColorPendingBandPrice = 0.0;
   g_nextCandleColorPendingTouchBarTime = 0;
   g_nextCandleColorPendingPattern = "";
   g_nextCandleColorPendingPatternBarTime = 0;
   g_nextCandleColorPendingPatternAnchorPrice = 0.0;
}

void _StartNextCandleColorPending(string direction,
                                  string pattern,
                                  double bandPrice,
                                  datetime touchBarTime,
                                  datetime patternBarTime,
                                  double patternAnchorPrice)
{
   g_nextCandleColorPendingActive = true;
   g_nextCandleColorPendingIsCall = (_NormalizeDirection(direction) == "call");
   g_nextCandleColorPendingBandPrice = bandPrice;
   g_nextCandleColorPendingTouchBarTime = touchBarTime;
   g_nextCandleColorPendingPattern = pattern;
   g_nextCandleColorPendingPatternBarTime = patternBarTime;
   g_nextCandleColorPendingPatternAnchorPrice = patternAnchorPrice;
   if(InpLogsDetalhados)
      Print("Filtro cor proxima vela: aguardando confirmacao. sym=", _Symbol,
            " dir=", (g_nextCandleColorPendingIsCall ? "call" : "put"),
            " pattern=", pattern);
   _RefreshChartUi();
}

bool _IsCandleColorFavorable(bool isCall, int shift)
{
   if(shift < 0 || shift >= Bars) return(false);
   if(isCall)
      return(Close[shift] > Open[shift]);
   return(Close[shift] < Open[shift]);
}

string _NextCandleColorConfirmStatusText()
{
   if(!g_nextCandleColorConfirmEnabled)
      return("Filtro desligado");
   if(g_nextCandleColorPendingActive)
   {
      string candleColor = (g_nextCandleColorPendingIsCall ? "verde" : "vermelha");
      return("Aguardando fechamento " + candleColor + " | " +
             (g_nextCandleColorPendingIsCall ? "CALL" : "PUT") +
             " " + _PatternShortLabel(g_nextCandleColorPendingPattern));
   }
   return("Confirma sinal so se a proxima vela fechar a favor");
}

bool _ProcessNextCandleColorPending()
{
   if(!g_nextCandleColorPendingActive) return(false);
   int shift = 1;
   if(shift >= Bars) return(false);

   bool isCall = g_nextCandleColorPendingIsCall;
   string direction = (isCall ? "call" : "put");
   string pattern = g_nextCandleColorPendingPattern;
   double bandPrice = g_nextCandleColorPendingBandPrice;
   datetime touchBarTime = g_nextCandleColorPendingTouchBarTime;
   bool confirmed = _IsCandleColorFavorable(isCall, shift);

   _ClearNextCandleColorPending();
   _RefreshChartUi();

   if(!confirmed)
   {
      if(InpLogsDetalhados)
         Print("Filtro cor proxima vela: sinal descartado. sym=", _Symbol,
               " dir=", direction,
               " pattern=", pattern,
               " candle_open=", DoubleToString(Open[shift], Digits),
               " candle_close=", DoubleToString(Close[shift], Digits));
      return(false);
   }

   if(InpLogsDetalhados)
      Print("Filtro cor proxima vela: confirmacao aprovada. sym=", _Symbol,
            " dir=", direction,
            " pattern=", pattern);

   _DrawNextCandleColorFlow(
      direction,
      pattern,
      g_nextCandleColorPendingPatternBarTime,
      g_nextCandleColorPendingPatternAnchorPrice,
      Time[shift],
      (isCall ? Low[shift] : High[shift]),
      Time[0],
      (isCall ? Low[0] : High[0])
   );

   if(g_skipUntilLossEnabled)
   {
      if(_HandleSkipCycleCandidate(direction, pattern, bandPrice, touchBarTime, Time[0]))
         return(true);
   }
   if(_ConsumeBlockedSignal(direction, pattern))
      return(true);

   return(_TriggerSignalAdvanced(direction,
                                 pattern,
                                 bandPrice,
                                 touchBarTime,
                                 Time[0],
                                 (isCall ? Low[0] : High[0]),
                                 Time[0],
                                 true,
                                 false));
}

bool _TriggerSignalAdvanced(string direction,
                            string pattern,
                            double bandPrice,
                            datetime touchBarTime,
                            datetime signalBarTime,
                            double signalAnchorPrice,
                            datetime pendingEntryBarTime,
                            bool pendingUseEntryBarOpen,
                            bool drawDefaultVisuals)
{
   string tf = _GetTimeframeString();
   string dir = _ResolveOperationalDirection(direction);
   if(!_CanEmitLiveSignal(signalBarTime, dir, pattern))
      return(false);
   if(_IsSessionOpenBlocked(TimeCurrent(), "trigger"))
      return(false);
   string fonte = _ResolveSignalFonte("");
   datetime signalTs = TimeCurrent();
   string levelId = "bb_" + pattern;
   string signalKey = _BuildSignalKey(_Symbol, dir, tf, signalTs, levelId, -1, bandPrice);
   double candleOpen = Open[0];
   if(pendingUseEntryBarOpen && pendingEntryBarTime > 0)
   {
      int entryShift = iBarShift(_Symbol, _Period, pendingEntryBarTime, true);
      if(entryShift >= 0 && entryShift < Bars)
         candleOpen = Open[entryShift];
   }
   if(candleOpen <= 0.0 && signalBarTime > 0)
   {
      int signalShift = iBarShift(_Symbol, _Period, signalBarTime, true);
      if(signalShift >= 0 && signalShift < Bars)
         candleOpen = Open[signalShift];
   }

   if(g_smartEntryEnabled)
   {
      bool okArm = _SendCloudTradeSignal(_Symbol, dir, tf, bandPrice, levelId, signalTs, signalKey, pattern, touchBarTime, "arm", candleOpen, 0.0, 0.0, "");
      if(!okArm) return(false);
      _StartSmartEntryPending(dir, pattern, bandPrice, levelId, signalTs, signalKey, touchBarTime, signalBarTime, signalAnchorPrice, pendingEntryBarTime, pendingUseEntryBarOpen, candleOpen, drawDefaultVisuals);

      // Resultado virtual + gale partem do ARM (mesmo se EXECUTE nao acontecer / timeout).
      if(drawDefaultVisuals)
      {
         int signalShiftArm = iBarShift(_Symbol, _Period, signalBarTime, true);
         if(signalShiftArm >= 0 && signalShiftArm < Bars)
            signalAnchorPrice = (dir == "call" ? Low[signalShiftArm] : High[signalShiftArm]);
         _DrawSignalArrow(dir, signalBarTime, signalAnchorPrice);
         _DrawPatternLabel(dir, pattern, signalBarTime, signalAnchorPrice);
      }
      _ActivatePendingAfterExecute(dir, pattern, signalTs, signalKey, pendingEntryBarTime, pendingUseEntryBarOpen, signalBarTime);
      _RememberLiveSignalCooldown(signalBarTime);
      g_lastTriggeredSignalBarTime = signalBarTime;
      return(true);
   }

   bool ok = _SendCloudTradeSignal(_Symbol, dir, tf, bandPrice, levelId, signalTs, signalKey, pattern, touchBarTime, "execute", candleOpen, 0.0, 0.0, "");
   if(!ok) return(false);
   if(InpAtivarScalper)
      _TryOpenScalperTrade(dir, signalKey, pattern);

   if(drawDefaultVisuals)
   {
      int signalShift = iBarShift(_Symbol, _Period, signalBarTime, true);
      if(signalShift >= 0 && signalShift < Bars)
         signalAnchorPrice = (dir == "call" ? Low[signalShift] : High[signalShift]);
      _DrawSignalArrow(dir, signalBarTime, signalAnchorPrice);
      _DrawPatternLabel(dir, pattern, signalBarTime, signalAnchorPrice);
   }

   g_pendingActive = true;
   g_pendingIsCall = (dir == "call");
   g_pendingEntryPrice = _EntryPriceForDirection(dir);
   g_pendingEntryBarTime = pendingEntryBarTime;
   g_pendingSignalTs = signalTs;
   g_pendingSignalKey = signalKey;
   g_pendingSignalTf = tf;
   g_pendingFonte = fonte;
   g_pendingPattern = pattern;
   g_pendingUseEntryBarOpen = pendingUseEntryBarOpen;
   _RememberLiveSignalCooldown(signalBarTime);
   g_lastTriggeredSignalBarTime = signalBarTime;

   if(InpLogsDetalhados)
      Print("Virtual pending iniciado: ", _Symbol, " ", dir,
            " entry_bar=", TimeToString(pendingEntryBarTime, TIME_DATE|TIME_MINUTES),
            " pattern=", pattern,
            " preclose=", (pendingUseEntryBarOpen ? "true" : "false"));
   return(true);
}

bool _TryPreCloseSignal()
{
   if(!g_preCloseEnabled) return(false);
   if(g_nextCandleColorConfirmEnabled) return(false);
   if(g_pendingActive) return(false);
   if(g_smartEntryActive) return(false);
   if(g_skipUntilLossEnabled && g_skipPendingActive) return(false);
   if(Bars < MathMax(10, InpPeriodoBandas + 5)) return(false);

   int tfSeconds = _CurrentTfSeconds();
   int leadSeconds = MathMax(1, InpPreCloseSegundos);
   datetime currentBarTime = Time[0];
   if(currentBarTime <= 0 || tfSeconds <= 0) return(false);
   if(g_lastTriggeredSignalBarTime == currentBarTime) return(false);

   int remaining = (int)((currentBarTime + tfSeconds) - TimeCurrent());
   if(remaining <= 0 || remaining > leadSeconds) return(false);

   double upperBand = iBands(_Symbol, _Period, InpPeriodoBandas, InpDesvioBandas, InpDeslocamentoBandas, InpPrecoAplicadoBandas, MODE_UPPER, 0);
   double lowerBand = iBands(_Symbol, _Period, InpPeriodoBandas, InpDesvioBandas, InpDeslocamentoBandas, InpPrecoAplicadoBandas, MODE_LOWER, 0);
   if(upperBand <= 0.0 || lowerBand <= 0.0) return(false);

   bool touchedLower = _TouchesLowerBand(0, lowerBand);
   bool touchedUpper = _TouchesUpperBand(0, upperBand);
   if(_UseTouchOnlyMode() || _UseTouchRsiOnlyMode())
   {
      string touchPattern = (_UseTouchOnlyMode() ? "touch" : "rsi");
      if(touchedLower && _TrendAllowsDirection("call", 0) && _AllowsDirectionForMode("call", 0))
      {
         datetime nextBarTime = currentBarTime + tfSeconds;
         return(_TriggerSignalAdvanced("call", touchPattern, lowerBand, currentBarTime, currentBarTime, Low[0], nextBarTime, true, true));
      }
      if(touchedUpper && _TrendAllowsDirection("put", 0) && _AllowsDirectionForMode("put", 0))
      {
         datetime nextBarTime2 = currentBarTime + tfSeconds;
         return(_TriggerSignalAdvanced("put", touchPattern, upperBand, currentBarTime, currentBarTime, High[0], nextBarTime2, true, true));
      }
      return(false);
   }

   bool lowerContext = (g_lowerTouchActive || touchedLower);
   bool upperContext = (g_upperTouchActive || touchedUpper);
   double lowerBandPrice = (touchedLower ? lowerBand : g_lowerTouchBandPrice);
   double upperBandPrice = (touchedUpper ? upperBand : g_upperTouchBandPrice);
   datetime lowerTouchTime = (touchedLower ? currentBarTime : g_lowerTouchBarTime);
   datetime upperTouchTime = (touchedUpper ? currentBarTime : g_upperTouchBarTime);
   string pattern = "";
   if(lowerContext && _TrendAllowsDirection("call", 0) && _IsBullishReversalPattern(0, pattern) && _AllowsDirectionForMode("call", 0))
   {
      datetime nextBarTime3 = currentBarTime + tfSeconds;
      return(_TriggerSignalAdvanced("call", pattern, lowerBandPrice, lowerTouchTime, currentBarTime, Low[0], nextBarTime3, true, true));
   }
   if(upperContext && _TrendAllowsDirection("put", 0) && _IsBearishReversalPattern(0, pattern) && _AllowsDirectionForMode("put", 0))
   {
      datetime nextBarTime4 = currentBarTime + tfSeconds;
      return(_TriggerSignalAdvanced("put", pattern, upperBandPrice, upperTouchTime, currentBarTime, High[0], nextBarTime4, true, true));
   }
   return(false);
}

void _ProcessSkipCyclePending()
{
   if(!g_skipPendingActive) return;

   int shift = iBarShift(_Symbol, _Period, g_skipPendingEntryBarTime, true);
   if(shift < 0 || shift == 0) return;

   double closePrice = iClose(_Symbol, _Period, shift);
   if(closePrice <= 0.0) return;

   double tol = MathMax(0, InpToleranciaResultadoPontos) * Point;
   double diff = (g_skipPendingIsCall ? (closePrice - g_skipPendingEntryPrice) : (g_skipPendingEntryPrice - closePrice));
   string resultValue = "draw";
   if(diff > tol) resultValue = "win";
   else if(diff < -tol) resultValue = "loss";

   _SendCloudSignalResult(_Symbol,
      (g_skipPendingIsCall ? "call" : "put"),
      g_skipPendingSignalTf,
      g_skipPendingSignalTs,
      g_skipPendingSignalKey,
      resultValue,
      diff / Point,
      closePrice,
      TimeCurrent(),
      g_skipPendingFonte,
      false,
      0,
      false);

   int currentState = _GetSkipCycleState();
   _SetSkipCycleState(_SkipCycleNextStateFromResult(resultValue, currentState));
   g_skipLastResult = _ToUpper(resultValue);
   g_skipLastSymbol = _Symbol;
   g_skipLastSent = g_skipPendingSent;
   if(InpLogsDetalhados)
      Print("Skip loss: avaliacao fechada. sym=", _Symbol,
            " dir=", (g_skipPendingIsCall ? "call" : "put"),
            " result=", resultValue,
            " pattern=", g_skipPendingPattern,
            " modo=", (g_skipPendingSent ? "real" : "virtual"),
            " next_state=", _SkipCycleStateLabel(_GetSkipCycleState()));

   _ClearLocalSkipCyclePending();
   _ClearSharedSkipCyclePending();
   _RefreshChartUi();
   _BroadcastConfigRefresh();
}

void _OnNewClosedBar()
{
   _AgeTouchWindows();

   int shift = 1;
   if(_ProcessNextCandleColorPending())
      return;
   if(g_lastTriggeredSignalBarTime == Time[shift])
      return;
   double upperBand = iBands(_Symbol, _Period, InpPeriodoBandas, InpDesvioBandas, InpDeslocamentoBandas, InpPrecoAplicadoBandas, MODE_UPPER, shift);
   double lowerBand = iBands(_Symbol, _Period, InpPeriodoBandas, InpDesvioBandas, InpDeslocamentoBandas, InpPrecoAplicadoBandas, MODE_LOWER, shift);
   if(upperBand <= 0.0 || lowerBand <= 0.0) return;

   bool touchedLower = _TouchesLowerBand(shift, lowerBand);
   bool touchedUpper = _TouchesUpperBand(shift, upperBand);

   if(touchedLower)
   {
      g_lowerTouchActive = true;
      g_lowerTouchBarsLeft = MathMax(1, InpMemoriaToqueCandles);
      g_lowerTouchBandPrice = lowerBand;
      g_lowerTouchBarTime = Time[shift];
      _DrawTouchMarker(true, Time[shift], Low[shift]);
      if(InpLogsDetalhados) Print("Bollinger: toque banda inferior detectado em ", TimeToString(Time[shift], TIME_DATE|TIME_MINUTES));
   }

   if(touchedUpper)
   {
      g_upperTouchActive = true;
      g_upperTouchBarsLeft = MathMax(1, InpMemoriaToqueCandles);
      g_upperTouchBandPrice = upperBand;
      g_upperTouchBarTime = Time[shift];
      _DrawTouchMarker(false, Time[shift], High[shift]);
      if(InpLogsDetalhados) Print("Bollinger: toque banda superior detectado em ", TimeToString(Time[shift], TIME_DATE|TIME_MINUTES));
   }

   if(g_pendingActive) return;
   if(g_smartEntryActive) return;
   if(g_skipUntilLossEnabled && g_skipPendingActive) return;

   if(_UseTouchOnlyMode() || _UseTouchRsiOnlyMode())
   {
      string touchPattern = (_UseTouchOnlyMode() ? "touch" : "rsi");
      if(touchedLower && _TrendAllowsDirection("call", shift) && _AllowsDirectionForMode("call", shift))
      {
         if(g_nextCandleColorConfirmEnabled)
         {
            _StartNextCandleColorPending("call", touchPattern, lowerBand, Time[shift], Time[shift], Low[shift]);
            g_lowerTouchActive = false;
            g_lowerTouchBarsLeft = 0;
            return;
         }
         if(g_skipUntilLossEnabled)
         {
            if(_HandleSkipCycleCandidate("call", touchPattern, lowerBand, Time[shift], Time[shift]))
            {
               g_lowerTouchActive = false;
               g_lowerTouchBarsLeft = 0;
               return;
            }
         }
         if(_ConsumeBlockedSignal("call", touchPattern)) return;
         _TriggerSignal("call", touchPattern, lowerBand, Time[shift]);
         g_lowerTouchActive = false;
         g_lowerTouchBarsLeft = 0;
         return;
      }

      if(touchedUpper && _TrendAllowsDirection("put", shift) && _AllowsDirectionForMode("put", shift))
      {
         if(g_nextCandleColorConfirmEnabled)
         {
            _StartNextCandleColorPending("put", touchPattern, upperBand, Time[shift], Time[shift], High[shift]);
            g_upperTouchActive = false;
            g_upperTouchBarsLeft = 0;
            return;
         }
         if(g_skipUntilLossEnabled)
         {
            if(_HandleSkipCycleCandidate("put", touchPattern, upperBand, Time[shift], Time[shift]))
            {
               g_upperTouchActive = false;
               g_upperTouchBarsLeft = 0;
               return;
            }
         }
         if(_ConsumeBlockedSignal("put", touchPattern)) return;
         _TriggerSignal("put", touchPattern, upperBand, Time[shift]);
         g_upperTouchActive = false;
         g_upperTouchBarsLeft = 0;
         return;
      }
      return;
   }

   string pattern = "";
   if(g_lowerTouchActive && _TrendAllowsDirection("call", shift) && _IsBullishReversalPattern(shift, pattern) && _AllowsDirectionForMode("call", shift))
   {
      if(g_nextCandleColorConfirmEnabled)
      {
         _StartNextCandleColorPending("call", pattern, g_lowerTouchBandPrice, g_lowerTouchBarTime, Time[shift], Low[shift]);
         g_lowerTouchActive = false;
         g_lowerTouchBarsLeft = 0;
         return;
      }
      if(g_skipUntilLossEnabled)
      {
         if(_HandleSkipCycleCandidate("call", pattern, g_lowerTouchBandPrice, g_lowerTouchBarTime, Time[shift]))
         {
            g_lowerTouchActive = false;
            g_lowerTouchBarsLeft = 0;
            return;
         }
      }
      if(_ConsumeBlockedSignal("call", pattern)) return;
      _TriggerSignal("call", pattern, g_lowerTouchBandPrice, g_lowerTouchBarTime);
      g_lowerTouchActive = false;
      g_lowerTouchBarsLeft = 0;
      return;
   }

   if(g_upperTouchActive && _TrendAllowsDirection("put", shift) && _IsBearishReversalPattern(shift, pattern) && _AllowsDirectionForMode("put", shift))
   {
      if(g_nextCandleColorConfirmEnabled)
      {
         _StartNextCandleColorPending("put", pattern, g_upperTouchBandPrice, g_upperTouchBarTime, Time[shift], High[shift]);
         g_upperTouchActive = false;
         g_upperTouchBarsLeft = 0;
         return;
      }
      if(g_skipUntilLossEnabled)
      {
         if(_HandleSkipCycleCandidate("put", pattern, g_upperTouchBandPrice, g_upperTouchBarTime, Time[shift]))
         {
            g_upperTouchActive = false;
            g_upperTouchBarsLeft = 0;
            return;
         }
      }
      if(_ConsumeBlockedSignal("put", pattern)) return;
      _TriggerSignal("put", pattern, g_upperTouchBandPrice, g_upperTouchBarTime);
      g_upperTouchActive = false;
      g_upperTouchBarsLeft = 0;
      return;
   }
}

void _AgeTouchWindows()
{
   if(g_lowerTouchActive)
   {
      g_lowerTouchBarsLeft--;
      if(g_lowerTouchBarsLeft <= 0)
      {
         g_lowerTouchActive = false;
         g_lowerTouchBandPrice = 0.0;
         g_lowerTouchBarTime = 0;
      }
   }

   if(g_upperTouchActive)
   {
      g_upperTouchBarsLeft--;
      if(g_upperTouchBarsLeft <= 0)
      {
         g_upperTouchActive = false;
         g_upperTouchBandPrice = 0.0;
         g_upperTouchBarTime = 0;
      }
   }
}

bool _TouchesLowerBand(int shift, double lowerBand)
{
   double nearTol = MathMax(0, g_bandNearToleranceCurrent) * Point;
   double penetration = MathMax(0, g_bandMinPenetrationCurrent) * Point;
   double low = Low[shift];
   double close = Close[shift];
   if(low > (lowerBand + nearTol)) return(false);
   if(penetration > 0.0 && low > (lowerBand - penetration)) return(false);
   if(g_requireCloseInsideBand && close < lowerBand) return(false);
   return(true);
}

bool _TouchesUpperBand(int shift, double upperBand)
{
   double nearTol = MathMax(0, g_bandNearToleranceCurrent) * Point;
   double penetration = MathMax(0, g_bandMinPenetrationCurrent) * Point;
   double high = High[shift];
   double close = Close[shift];
   if(high < (upperBand - nearTol)) return(false);
   if(penetration > 0.0 && high < (upperBand + penetration)) return(false);
   if(g_requireCloseInsideBand && close > upperBand) return(false);
   return(true);
}

void _BackfillHistoricalVisuals()
{
   int maxShift = MathMin(Bars - 2, _VisualHistoryBars());
   if(maxShift < 3) return;

   _ResetLocalScores();
   bool lowerActive = false;
   bool upperActive = false;
   int lowerBarsLeft = 0;
   int upperBarsLeft = 0;
   double lowerBandPrice = 0.0;
   double upperBandPrice = 0.0;
   datetime lowerTouchBarTime = 0;
   datetime upperTouchBarTime = 0;
   bool histNextCandleConfirmActive = false;
   bool histNextCandleConfirmIsCall = false;
   double histNextCandleConfirmBandPrice = 0.0;
   datetime histNextCandleConfirmTouchBarTime = 0;
   string histNextCandleConfirmPattern = "";
   int histNextCandlePatternShift = -1;
   int histConsecutiveLosses = 0;
   int histBlockRemainingSignals = 0;
   int histSkipCycleState = BB_SKIP_WAIT_LOSS;
   datetime histLastAcceptedSignalTime = 0;

   for(int shift = maxShift; shift >= 1; shift--)
   {
      if(histNextCandleConfirmActive)
      {
         string confirmDir = (histNextCandleConfirmIsCall ? "call" : "put");
         if(_IsCandleColorFavorable(histNextCandleConfirmIsCall, shift))
         {
            string histConfirmedResult = "";
            if(_ResolveHistoricalSignalResult(confirmDir, shift, histConfirmedResult))
            {
               if(g_skipUntilLossEnabled)
               {
                  datetime histConfirmedSignalBarTime = Time[shift - 1];
                  if(_ShouldSendSkipCycleSignal(histSkipCycleState) &&
                     _AcceptHistoricalSignalByCooldown(histConfirmedSignalBarTime, histLastAcceptedSignalTime))
                  {
                     _DrawNextCandleColorFlow(
                        confirmDir,
                        histNextCandleConfirmPattern,
                        Time[histNextCandlePatternShift],
                        (histNextCandleConfirmIsCall ? Low[histNextCandlePatternShift] : High[histNextCandlePatternShift]),
                        Time[shift],
                        (histNextCandleConfirmIsCall ? Low[shift] : High[shift]),
                        Time[shift - 1],
                        (histNextCandleConfirmIsCall ? Low[shift - 1] : High[shift - 1])
                     );
                     _ApplyHistoricalResultToLocalScores(histConfirmedResult, histNextCandleConfirmPattern, Time[shift - 1]);
                  }
                  histSkipCycleState = _SkipCycleNextStateFromResult(histConfirmedResult, histSkipCycleState);
               }
               else if(histBlockRemainingSignals > 0)
                  histBlockRemainingSignals--;
               else
               {
                  datetime histConfirmedSignalBarTime2 = Time[shift - 1];
                  if(_AcceptHistoricalSignalByCooldown(histConfirmedSignalBarTime2, histLastAcceptedSignalTime))
                  {
                     _DrawNextCandleColorFlow(
                        confirmDir,
                        histNextCandleConfirmPattern,
                        Time[histNextCandlePatternShift],
                        (histNextCandleConfirmIsCall ? Low[histNextCandlePatternShift] : High[histNextCandlePatternShift]),
                        Time[shift],
                        (histNextCandleConfirmIsCall ? Low[shift] : High[shift]),
                        Time[shift - 1],
                        (histNextCandleConfirmIsCall ? Low[shift - 1] : High[shift - 1])
                     );
                     _UpdateHistoricalLossBlockState(confirmDir, shift, histConsecutiveLosses, histBlockRemainingSignals);
                     _ApplyHistoricalResultToLocalScores(histConfirmedResult, histNextCandleConfirmPattern, Time[shift - 1]);
                  }
               }
            }
         }
         histNextCandleConfirmActive = false;
         histNextCandleConfirmIsCall = false;
         histNextCandleConfirmBandPrice = 0.0;
         histNextCandleConfirmTouchBarTime = 0;
         histNextCandleConfirmPattern = "";
         histNextCandlePatternShift = -1;
      }

      if(lowerActive)
      {
         lowerBarsLeft--;
         if(lowerBarsLeft <= 0)
         {
            lowerActive = false;
            lowerBandPrice = 0.0;
            lowerTouchBarTime = 0;
         }
      }

      if(upperActive)
      {
         upperBarsLeft--;
         if(upperBarsLeft <= 0)
         {
            upperActive = false;
            upperBandPrice = 0.0;
            upperTouchBarTime = 0;
         }
      }

      double upperBand = iBands(_Symbol, _Period, InpPeriodoBandas, InpDesvioBandas, InpDeslocamentoBandas, InpPrecoAplicadoBandas, MODE_UPPER, shift);
      double lowerBand = iBands(_Symbol, _Period, InpPeriodoBandas, InpDesvioBandas, InpDeslocamentoBandas, InpPrecoAplicadoBandas, MODE_LOWER, shift);
      if(upperBand <= 0.0 || lowerBand <= 0.0) continue;

      bool touchedLower = _TouchesLowerBand(shift, lowerBand);
      bool touchedUpper = _TouchesUpperBand(shift, upperBand);

      if(touchedLower)
      {
         _DrawTouchMarker(true, Time[shift], Low[shift]);
      if((_UseTouchOnlyMode() || _UseTouchRsiOnlyMode()) && _TrendAllowsDirection("call", shift) && _AllowsDirectionForMode("call", shift))
         {
         string touchPattern = (_UseTouchOnlyMode() ? "touch" : "rsi");
            if(g_nextCandleColorConfirmEnabled)
            {
               histNextCandleConfirmActive = true;
               histNextCandleConfirmIsCall = true;
               histNextCandleConfirmBandPrice = lowerBand;
               histNextCandleConfirmTouchBarTime = Time[shift];
            histNextCandleConfirmPattern = touchPattern;
               histNextCandlePatternShift = shift;
               continue;
            }
            string histResult = "";
            if(_ResolveHistoricalSignalResult("call", shift, histResult))
            {
               if(g_skipUntilLossEnabled)
               {
                  if(_ShouldSendSkipCycleSignal(histSkipCycleState) &&
                     _AcceptHistoricalSignalByCooldown(Time[shift], histLastAcceptedSignalTime))
                  {
                    _DrawHistoricalSignal("call", touchPattern, shift, lowerBand, Time[shift]);
                    _ApplyHistoricalResultToLocalScores(histResult, touchPattern, Time[shift - 1]);
                  }
                  histSkipCycleState = _SkipCycleNextStateFromResult(histResult, histSkipCycleState);
               }
               else if(histBlockRemainingSignals > 0)
                  histBlockRemainingSignals--;
               else
               {
                  if(_AcceptHistoricalSignalByCooldown(Time[shift], histLastAcceptedSignalTime))
                  {
                     _DrawHistoricalSignal("call", touchPattern, shift, lowerBand, Time[shift]);
                     _UpdateHistoricalLossBlockState("call", shift, histConsecutiveLosses, histBlockRemainingSignals);
                     _ApplyHistoricalResultToLocalScores(histResult, touchPattern, Time[shift - 1]);
                  }
               }
            }
         }
         else
         {
            lowerActive = true;
            lowerBarsLeft = MathMax(1, InpMemoriaToqueCandles);
            lowerBandPrice = lowerBand;
            lowerTouchBarTime = Time[shift];
         }
      }

      if(touchedUpper)
      {
         _DrawTouchMarker(false, Time[shift], High[shift]);
      if((_UseTouchOnlyMode() || _UseTouchRsiOnlyMode()) && _TrendAllowsDirection("put", shift) && _AllowsDirectionForMode("put", shift))
         {
         string touchPattern = (_UseTouchOnlyMode() ? "touch" : "rsi");
            if(g_nextCandleColorConfirmEnabled)
            {
               histNextCandleConfirmActive = true;
               histNextCandleConfirmIsCall = false;
               histNextCandleConfirmBandPrice = upperBand;
               histNextCandleConfirmTouchBarTime = Time[shift];
            histNextCandleConfirmPattern = touchPattern;
               histNextCandlePatternShift = shift;
               continue;
            }
            string histResult2 = "";
            if(_ResolveHistoricalSignalResult("put", shift, histResult2))
            {
               if(g_skipUntilLossEnabled)
               {
                  if(_ShouldSendSkipCycleSignal(histSkipCycleState) &&
                     _AcceptHistoricalSignalByCooldown(Time[shift], histLastAcceptedSignalTime))
                  {
                    _DrawHistoricalSignal("put", touchPattern, shift, upperBand, Time[shift]);
                    _ApplyHistoricalResultToLocalScores(histResult2, touchPattern, Time[shift - 1]);
                  }
                  histSkipCycleState = _SkipCycleNextStateFromResult(histResult2, histSkipCycleState);
               }
               else if(histBlockRemainingSignals > 0)
                  histBlockRemainingSignals--;
               else
               {
                  if(_AcceptHistoricalSignalByCooldown(Time[shift], histLastAcceptedSignalTime))
                  {
                     _DrawHistoricalSignal("put", touchPattern, shift, upperBand, Time[shift]);
                     _UpdateHistoricalLossBlockState("put", shift, histConsecutiveLosses, histBlockRemainingSignals);
                     _ApplyHistoricalResultToLocalScores(histResult2, touchPattern, Time[shift - 1]);
                  }
               }
            }
         }
         else
         {
            upperActive = true;
            upperBarsLeft = MathMax(1, InpMemoriaToqueCandles);
            upperBandPrice = upperBand;
            upperTouchBarTime = Time[shift];
         }
      }

      if(_UseTouchOnlyMode() || _UseTouchRsiOnlyMode())
         continue;

      string pattern = "";
      if(lowerActive && _TrendAllowsDirection("call", shift) && _IsBullishReversalPattern(shift, pattern) && _AllowsDirectionForMode("call", shift))
      {
         if(g_nextCandleColorConfirmEnabled)
         {
            histNextCandleConfirmActive = true;
            histNextCandleConfirmIsCall = true;
            histNextCandleConfirmBandPrice = lowerBandPrice;
            histNextCandleConfirmTouchBarTime = lowerTouchBarTime;
            histNextCandleConfirmPattern = pattern;
            histNextCandlePatternShift = shift;
            lowerActive = false;
            lowerBarsLeft = 0;
            continue;
         }
         string histResult3 = "";
         if(_ResolveHistoricalSignalResult("call", shift, histResult3))
         {
            if(g_skipUntilLossEnabled)
            {
               if(_ShouldSendSkipCycleSignal(histSkipCycleState) &&
                  _AcceptHistoricalSignalByCooldown(Time[shift], histLastAcceptedSignalTime))
               {
                  _DrawHistoricalSignal("call", pattern, shift, lowerBandPrice, lowerTouchBarTime);
                  _ApplyHistoricalResultToLocalScores(histResult3, pattern, Time[shift - 1]);
               }
               histSkipCycleState = _SkipCycleNextStateFromResult(histResult3, histSkipCycleState);
            }
            else if(histBlockRemainingSignals > 0)
               histBlockRemainingSignals--;
            else
            {
               if(_AcceptHistoricalSignalByCooldown(Time[shift], histLastAcceptedSignalTime))
               {
                  _DrawHistoricalSignal("call", pattern, shift, lowerBandPrice, lowerTouchBarTime);
                  _UpdateHistoricalLossBlockState("call", shift, histConsecutiveLosses, histBlockRemainingSignals);
                  _ApplyHistoricalResultToLocalScores(histResult3, pattern, Time[shift - 1]);
               }
            }
         }
         lowerActive = false;
         lowerBarsLeft = 0;
      }
      else if(upperActive && _TrendAllowsDirection("put", shift) && _IsBearishReversalPattern(shift, pattern) && _AllowsDirectionForMode("put", shift))
      {
         if(g_nextCandleColorConfirmEnabled)
         {
            histNextCandleConfirmActive = true;
            histNextCandleConfirmIsCall = false;
            histNextCandleConfirmBandPrice = upperBandPrice;
            histNextCandleConfirmTouchBarTime = upperTouchBarTime;
            histNextCandleConfirmPattern = pattern;
            histNextCandlePatternShift = shift;
            upperActive = false;
            upperBarsLeft = 0;
            continue;
         }
         string histResult4 = "";
         if(_ResolveHistoricalSignalResult("put", shift, histResult4))
         {
            if(g_skipUntilLossEnabled)
            {
               if(_ShouldSendSkipCycleSignal(histSkipCycleState) &&
                  _AcceptHistoricalSignalByCooldown(Time[shift], histLastAcceptedSignalTime))
               {
                  _DrawHistoricalSignal("put", pattern, shift, upperBandPrice, upperTouchBarTime);
                  _ApplyHistoricalResultToLocalScores(histResult4, pattern, Time[shift - 1]);
               }
               histSkipCycleState = _SkipCycleNextStateFromResult(histResult4, histSkipCycleState);
            }
            else if(histBlockRemainingSignals > 0)
               histBlockRemainingSignals--;
            else
            {
               if(_AcceptHistoricalSignalByCooldown(Time[shift], histLastAcceptedSignalTime))
               {
                  _DrawHistoricalSignal("put", pattern, shift, upperBandPrice, upperTouchBarTime);
                  _UpdateHistoricalLossBlockState("put", shift, histConsecutiveLosses, histBlockRemainingSignals);
                  _ApplyHistoricalResultToLocalScores(histResult4, pattern, Time[shift - 1]);
               }
            }
         }
         upperActive = false;
         upperBarsLeft = 0;
      }
   }
}

void _DrawHistoricalSignal(string direction, string pattern, int shift, double bandPrice, datetime touchBarTime)
{
   string dir = _ResolveOperationalDirection(direction);
   if(dir == "unknown" || shift < 1 || shift >= Bars) return;
   _DrawSignalArrow(dir, Time[shift], (dir == "call" ? Low[shift] : High[shift]));
   _DrawPatternLabel(dir, pattern, Time[shift], (dir == "call" ? Low[shift] : High[shift]));
}

bool _UseCandlePatternMode()
{
   return(g_signalModeCurrent == BB_SIGNAL_TOUCH_PATTERN || g_signalModeCurrent == BB_SIGNAL_TOUCH_RSI_PATTERN);
}

bool _UseTouchOnlyMode()
{
   return(g_signalModeCurrent == BB_SIGNAL_TOUCH_ONLY);
}

bool _UseTouchRsiOnlyMode()
{
   return(g_signalModeCurrent == BB_SIGNAL_TOUCH_RSI);
}

bool _UseRsiInCurrentMode()
{
   return(g_signalModeCurrent == BB_SIGNAL_TOUCH_RSI || g_signalModeCurrent == BB_SIGNAL_TOUCH_RSI_PATTERN);
}

bool _AllowsDirectionForMode(string direction, int shift)
{
   if(_UseRsiInCurrentMode())
      return(_RsiAllowsDirection(direction, shift));
   return(true);
}

int _GetTrendState(int shift)
{
   if(!g_useEmaTrendFilter) return(0);

   int slowPeriod = MathMax(2, g_emaSlowPeriodCurrent);
   int lookback = MathMax(1, g_trendSlopeLookbackCurrent);
   if(shift + lookback >= Bars) return(0);

   double slowNow = iMA(_Symbol, _Period, slowPeriod, 0, MODE_EMA, PRICE_CLOSE, shift);
   double slowPrev = iMA(_Symbol, _Period, slowPeriod, 0, MODE_EMA, PRICE_CLOSE, shift + lookback);
   double closeNow = iClose(_Symbol, _Period, shift);
   if(slowNow <= 0.0 || slowPrev <= 0.0 || closeNow <= 0.0) return(0);

   double slowSlope = slowNow - slowPrev;
   if(closeNow > slowNow && slowSlope >= 0.0) return(1);
   if(closeNow < slowNow && slowSlope <= 0.0) return(-1);
   return(0);
}

bool _TrendAllowsDirection(string direction, int shift)
{
   int trendState = _GetTrendState(shift);
   if(trendState == 0) return(true);
   string dir = _NormalizeDirection(direction);
   if(dir == "call") return(trendState > 0);
   if(dir == "put") return(trendState < 0);
   return(false);
}

string _TrendName(int trendState)
{
   if(!g_useEmaTrendFilter) return("filtro desligado");
   if(trendState > 0) return("alta");
   if(trendState < 0) return("baixa");
   return("lateral");
}

string _TrendEntryScopeText(int trendState)
{
   if(!g_useEmaTrendFilter) return("compra e venda");
   if(trendState > 0) return("somente compra");
   if(trendState < 0) return("somente venda");
   return("compra e venda");
}

string _TrendStatusText(int shift)
{
   int trendState = _GetTrendState(shift);
   if(!g_useEmaTrendFilter)
      return("Tendencia: filtro desligado | Entradas: compra e venda");
   return("Tendencia: " + _TrendName(trendState) + " | Entradas: " + _TrendEntryScopeText(trendState));
}

bool _ConsumeBlockedSignal(string direction, string pattern)
{
   if(!InpBloquearSequenciaLoss) return(false);
   if(g_blockRemainingSignals <= 0) return(false);
   g_blockRemainingSignals--;
   if(InpLogsDetalhados)
      Print("Sinal bloqueado por sequencia de losses: sym=", _Symbol, " dir=", direction, " pattern=", pattern,
            " restantes=", IntegerToString(g_blockRemainingSignals));
   g_lowerTouchActive = false;
   g_upperTouchActive = false;
   g_lowerTouchBarsLeft = 0;
   g_upperTouchBarsLeft = 0;
   return(true);
}

void _UpdateLossBlockState(string resultValue)
{
   if(!InpBloquearSequenciaLoss) return;

   string resultNorm = _ToLower(StringTrimLeft(StringTrimRight(resultValue)));
   if(resultNorm == "loss")
   {
      g_consecutiveLosses++;
      if(g_consecutiveLosses >= MathMax(1, InpQtdLossesBloqueio))
      {
         g_blockRemainingSignals = MathMax(0, InpQtdSinaisBloquear);
         g_consecutiveLosses = 0;
         if(InpLogsDetalhados)
            Print("Bloqueio ativado apos sequencia de losses: sym=", _Symbol, " bloquear_proximos=", IntegerToString(g_blockRemainingSignals));
      }
      return;
   }

   if(resultNorm == "win" || resultNorm == "draw")
      g_consecutiveLosses = 0;
}

bool _ResolveHistoricalSignalResult(string direction, int signalShift, string &resultValue)
{
   resultValue = "";
   int entryShift = signalShift - 1;
   if(entryShift <= 0 || entryShift >= Bars) return(false);

   double entryPrice = Open[entryShift];
   double closePrice = Close[entryShift];
   if(entryPrice <= 0.0 || closePrice <= 0.0) return(false);

   double tol = MathMax(0, InpToleranciaResultadoPontos) * Point;
   bool isCall = (_NormalizeDirection(direction) == "call");
   double diff = (isCall ? (closePrice - entryPrice) : (entryPrice - closePrice));
   resultValue = "draw";
   if(diff > tol) resultValue = "win";
   else if(diff < -tol) resultValue = "loss";
   return(true);
}

void _UpdateHistoricalLossBlockState(string direction, int signalShift, int &consecutiveLosses, int &blockRemainingSignals)
{
   if(!InpBloquearSequenciaLoss) return;

   string resultValue = "";
   if(!_ResolveHistoricalSignalResult(direction, signalShift, resultValue)) return;
   if(resultValue == "loss")
   {
      consecutiveLosses++;
      if(consecutiveLosses >= MathMax(1, InpQtdLossesBloqueio))
      {
         blockRemainingSignals = MathMax(0, InpQtdSinaisBloquear);
         consecutiveLosses = 0;
      }
      return;
   }

   if(resultValue == "win" || resultValue == "draw")
      consecutiveLosses = 0;
}

bool _RsiAllowsDirection(string direction, int shift)
{
   if(!InpUsarFiltroRsi) return(true);
   if(shift < 0 || shift >= Bars) return(false);

   int period = MathMax(2, g_rsiPeriodCurrent);
   datetime barTime = Time[shift];
   if(barTime <= 0) return(false);

   int rsiShift = iBarShift(_Symbol, PERIOD_M15, barTime, false);
   if(rsiShift < 0) return(false);

   double rsi = iRSI(_Symbol, PERIOD_M15, period, PRICE_CLOSE, rsiShift);
   if(rsi <= 0.0 || rsi > 100.0) return(false);

   string dir = _NormalizeDirection(direction);
   if(dir == "call")
      return(rsi <= g_rsiOversoldCurrent);
   if(dir == "put")
      return(rsi >= g_rsiOverboughtCurrent);
   return(false);
}

bool _IsBullishReversalPattern(int shift, string &pattern)
{
   pattern = "";
   if(g_enableBullishEngulfing && _IsBullishEngulfing(shift))
   {
      pattern = "bullish_engulfing";
      return(true);
   }
   if(g_enableHaramiAlta && _IsHaramiAlta(shift))
   {
      pattern = "harami_alta";
      return(true);
   }
   if(g_enablePiercingLine && _IsPiercingLine(shift))
   {
      pattern = "piercing_line";
      return(true);
   }
   if(g_enableMorningStar && _IsMorningStar(shift))
   {
      pattern = "morning_star";
      return(true);
   }
   if(g_enableHammer && _IsHammer(shift))
   {
      pattern = "hammer";
      return(true);
   }
   if(g_enableDoji && _IsDoji(shift))
   {
      pattern = "doji";
      return(true);
   }
   return(false);
}

bool _IsBearishReversalPattern(int shift, string &pattern)
{
   pattern = "";
   if(g_enableBearishEngulfing && _IsBearishEngulfing(shift))
   {
      pattern = "bearish_engulfing";
      return(true);
   }
   if(g_enableHaramiBaixa && _IsHaramiBaixa(shift))
   {
      pattern = "harami_baixa";
      return(true);
   }
   if(g_enableDarkCloudCover && _IsDarkCloudCover(shift))
   {
      pattern = "dark_cloud_cover";
      return(true);
   }
   if(g_enableEveningStar && _IsEveningStar(shift))
   {
      pattern = "evening_star";
      return(true);
   }
   if(g_enableShootingStar && _IsShootingStar(shift))
   {
      pattern = "shooting_star";
      return(true);
   }
   if(g_enableDoji && _IsDoji(shift))
   {
      pattern = "doji";
      return(true);
   }
   return(false);
}

bool _IsDoji(int shift)
{
   double bodyPts = _BodyPoints(shift);
   if(bodyPts > MathMax(0.0, InpCorpoMaximoDojiPontos)) return(false);
   double rangePts = (High[shift] - Low[shift]) / Point;
   if(rangePts <= bodyPts) return(false);
   return(true);
}

bool _IsBullishEngulfing(int shift)
{
   if(shift + 1 >= Bars) return(false);
   double o1 = Open[shift],  c1 = Close[shift];
   double o2 = Open[shift + 1], c2 = Close[shift + 1];
   if(c1 <= o1 || c2 >= o2) return(false);
   if(_BodyPoints(shift) < InpCorpoMinimoPontos || _BodyPoints(shift + 1) < InpCorpoMinimoPontos) return(false);
   return(o1 <= c2 && c1 >= o2);
}

bool _IsBearishEngulfing(int shift)
{
   if(shift + 1 >= Bars) return(false);
   double o1 = Open[shift],  c1 = Close[shift];
   double o2 = Open[shift + 1], c2 = Close[shift + 1];
   if(c1 >= o1 || c2 <= o2) return(false);
   if(_BodyPoints(shift) < InpCorpoMinimoPontos || _BodyPoints(shift + 1) < InpCorpoMinimoPontos) return(false);
   return(o1 >= c2 && c1 <= o2);
}

bool _IsHaramiAlta(int shift)
{
   if(shift + 1 >= Bars) return(false);
   double o1 = Open[shift],  c1 = Close[shift];
   double o2 = Open[shift + 1], c2 = Close[shift + 1];
   if(c1 <= o1 || c2 >= o2) return(false);
   if(_BodyPoints(shift) < InpCorpoMinimoPontos || _BodyPoints(shift + 1) < InpCorpoMinimoPontos) return(false);
   double prevBodyHigh = MathMax(o2, c2);
   double prevBodyLow = MathMin(o2, c2);
   double currBodyHigh = MathMax(o1, c1);
   double currBodyLow = MathMin(o1, c1);
   return(currBodyHigh <= prevBodyHigh && currBodyLow >= prevBodyLow);
}

bool _IsHaramiBaixa(int shift)
{
   if(shift + 1 >= Bars) return(false);
   double o1 = Open[shift],  c1 = Close[shift];
   double o2 = Open[shift + 1], c2 = Close[shift + 1];
   if(c1 >= o1 || c2 <= o2) return(false);
   if(_BodyPoints(shift) < InpCorpoMinimoPontos || _BodyPoints(shift + 1) < InpCorpoMinimoPontos) return(false);
   double prevBodyHigh = MathMax(o2, c2);
   double prevBodyLow = MathMin(o2, c2);
   double currBodyHigh = MathMax(o1, c1);
   double currBodyLow = MathMin(o1, c1);
   return(currBodyHigh <= prevBodyHigh && currBodyLow >= prevBodyLow);
}

bool _IsHammer(int shift)
{
   double body = _BodySize(shift);
   if(body < InpCorpoMinimoPontos * Point) return(false);
   double lower = _LowerWick(shift);
   double upper = _UpperWick(shift);
   return(lower >= body * InpRelacaoSombraMartelo && upper <= body * InpPavioOpostoMaxCorpo);
}

bool _IsShootingStar(int shift)
{
   double body = _BodySize(shift);
   if(body < InpCorpoMinimoPontos * Point) return(false);
   double lower = _LowerWick(shift);
   double upper = _UpperWick(shift);
   return(upper >= body * InpRelacaoSombraMartelo && lower <= body * InpPavioOpostoMaxCorpo);
}

bool _IsPiercingLine(int shift)
{
   if(shift + 1 >= Bars) return(false);
   double o1 = Open[shift], c1 = Close[shift];
   double o2 = Open[shift + 1], c2 = Close[shift + 1];
   if(c1 <= o1 || c2 >= o2) return(false);
   if(_BodyPoints(shift) < InpCorpoMinimoPontos || _BodyPoints(shift + 1) < InpCorpoMinimoPontos) return(false);
   double midPrev = (o2 + c2) * 0.5;
   if(c1 <= midPrev) return(false);
   if(c1 >= o2) return(false);
   if(o1 > c2) return(false);
   return(true);
}

bool _IsDarkCloudCover(int shift)
{
   if(shift + 1 >= Bars) return(false);
   double o1 = Open[shift], c1 = Close[shift];
   double o2 = Open[shift + 1], c2 = Close[shift + 1];
   if(c1 >= o1 || c2 <= o2) return(false);
   if(_BodyPoints(shift) < InpCorpoMinimoPontos || _BodyPoints(shift + 1) < InpCorpoMinimoPontos) return(false);
   double midPrev = (o2 + c2) * 0.5;
   if(c1 >= midPrev) return(false);
   if(c1 <= o2) return(false);
   if(o1 < c2) return(false);
   return(true);
}

bool _IsMorningStar(int shift)
{
   if(shift + 2 >= Bars) return(false);
   double o0 = Open[shift], c0 = Close[shift];
   double o1 = Open[shift + 1], c1 = Close[shift + 1];
   double o2 = Open[shift + 2], c2 = Close[shift + 2];
   double body0 = _BodyPoints(shift);
   double body1 = _BodyPoints(shift + 1);
   double body2 = _BodyPoints(shift + 2);
   double smallBodyMax = MathMax(InpCorpoMaximoDojiPontos * 2.0, InpCorpoMinimoPontos * 0.6);
   if(c0 <= o0 || c2 >= o2) return(false);
   if(body0 < InpCorpoMinimoPontos || body2 < InpCorpoMinimoPontos) return(false);
   if(body1 > smallBodyMax) return(false);
   if(MathMin(o1, c1) > c2) return(false);
   if(c0 <= ((o2 + c2) * 0.5)) return(false);
   return(true);
}

bool _IsEveningStar(int shift)
{
   if(shift + 2 >= Bars) return(false);
   double o0 = Open[shift], c0 = Close[shift];
   double o1 = Open[shift + 1], c1 = Close[shift + 1];
   double o2 = Open[shift + 2], c2 = Close[shift + 2];
   double body0 = _BodyPoints(shift);
   double body1 = _BodyPoints(shift + 1);
   double body2 = _BodyPoints(shift + 2);
   double smallBodyMax = MathMax(InpCorpoMaximoDojiPontos * 2.0, InpCorpoMinimoPontos * 0.6);
   if(c0 >= o0 || c2 <= o2) return(false);
   if(body0 < InpCorpoMinimoPontos || body2 < InpCorpoMinimoPontos) return(false);
   if(body1 > smallBodyMax) return(false);
   if(MathMax(o1, c1) < c2) return(false);
   if(c0 >= ((o2 + c2) * 0.5)) return(false);
   return(true);
}

double _BodySize(int shift)
{
   return(MathAbs(Close[shift] - Open[shift]));
}

double _BodyPoints(int shift)
{
   return(_BodySize(shift) / Point);
}

double _UpperWick(int shift)
{
   double top = MathMax(Open[shift], Close[shift]);
   return(MathMax(0.0, High[shift] - top));
}

double _LowerWick(int shift)
{
   double bottom = MathMin(Open[shift], Close[shift]);
   return(MathMax(0.0, bottom - Low[shift]));
}

void _TriggerSignal(string direction, string pattern, double bandPrice, datetime touchBarTime)
{
   string dir = _ResolveOperationalDirection(direction);
   _TriggerSignalAdvanced(direction,
                          pattern,
                          bandPrice,
                          touchBarTime,
                          Time[1],
                          (dir == "call" ? Low[1] : High[1]),
                          Time[0],
                          false,
                          true);
}

double _EntryPriceForDirection(string direction)
{
   string dir = _NormalizeDirection(direction);
   if(dir == "call")
   {
      double askNow = MarketInfo(_Symbol, MODE_ASK);
      if(askNow <= 0.0) askNow = Ask;
      return(askNow);
   }

   double bidNow = MarketInfo(_Symbol, MODE_BID);
   if(bidNow <= 0.0) bidNow = Bid;
   return(bidNow);
}

int _VolumeDigitsFromStep(double step)
{
   int digits = 0;
   double scaled = step;
   while(digits < 8 && MathAbs(scaled - MathRound(scaled)) > 0.0000001)
   {
      scaled *= 10.0;
      digits++;
   }
   return(digits);
}

double _NormalizeScalperLots(double requestedLots)
{
   double minLot = MarketInfo(_Symbol, MODE_MINLOT);
   double maxLot = MarketInfo(_Symbol, MODE_MAXLOT);
   double stepLot = MarketInfo(_Symbol, MODE_LOTSTEP);
   if(minLot <= 0.0) minLot = 0.01;
   if(maxLot <= 0.0) maxLot = MathMax(minLot, requestedLots);
   if(stepLot <= 0.0) stepLot = 0.01;

   double lots = requestedLots;
   if(lots < minLot) lots = minLot;
   if(lots > maxLot) lots = maxLot;

   double steps = MathFloor(((lots - minLot) / stepLot) + 0.0000001);
   lots = minLot + (steps * stepLot);
   if(lots < minLot) lots = minLot;
   if(lots > maxLot) lots = maxLot;
   return(NormalizeDouble(lots, _VolumeDigitsFromStep(stepLot)));
}

bool _HasOpenScalperTrade()
{
   for(int i = OrdersTotal() - 1; i >= 0; i--)
   {
      if(!OrderSelect(i, SELECT_BY_POS, MODE_TRADES))
         continue;
      if(OrderSymbol() != _Symbol)
         continue;
      int type = OrderType();
      if(type == OP_BUY || type == OP_SELL)
         return(true);
   }
   return(false);
}

bool _TryOpenScalperTrade(string direction, string signalKey, string pattern)
{
   string dir = _ResolveOperationalDirection(direction);
   if(dir == "unknown")
      return(false);

   if(_HasOpenScalperTrade())
   {
      if(InpLogsDetalhados)
         Print("Scalper ignorado: ja existe ordem aberta em ", _Symbol, " signal_key=", signalKey);
      return(false);
   }

   RefreshRates();

   double pointValue = Point;
   if(pointValue <= 0.0)
   {
      if(InpLogsDetalhados)
         Print("Scalper falhou: point invalido para ", _Symbol, " signal_key=", signalKey);
      return(false);
   }

   double volume = _NormalizeScalperLots(InpLoteScalper);
   if(volume <= 0.0)
   {
      if(InpLogsDetalhados)
         Print("Scalper falhou: lote invalido ", DoubleToString(InpLoteScalper, 2), " em ", _Symbol);
      return(false);
   }

   int minStopPoints = (int)MathMax(0, MarketInfo(_Symbol, MODE_STOPLEVEL));
   int tpPoints = MathMax(MathMax(1, InpTakeProfitScalperPontos), minStopPoints);
   int slPoints = MathMax(MathMax(1, InpStopLossScalperPontos), minStopPoints);
   double price = _EntryPriceForDirection(dir);
   if(price <= 0.0)
   {
      if(InpLogsDetalhados)
         Print("Scalper falhou: preco de entrada invalido em ", _Symbol, " signal_key=", signalKey);
      return(false);
   }

   int orderType = OP_BUY;
   double sl = 0.0;
   double tp = 0.0;
   if(dir == "call")
   {
      orderType = OP_BUY;
      sl = NormalizeDouble(price - (slPoints * pointValue), Digits);
      tp = NormalizeDouble(price + (tpPoints * pointValue), Digits);
   }
   else
   {
      orderType = OP_SELL;
      sl = NormalizeDouble(price + (slPoints * pointValue), Digits);
      tp = NormalizeDouble(price - (tpPoints * pointValue), Digits);
   }

   int ticket = OrderSend(_Symbol, orderType, volume, price, 20, sl, tp, "BB Scalper", 260607, 0, clrNONE);
   if(ticket < 0)
   {
      Print("Scalper falhou: sym=", _Symbol,
            " dir=", dir,
            " pattern=", pattern,
            " signal_key=", signalKey,
            " err=", IntegerToString(GetLastError()));
      return(false);
   }

   Print("Scalper aberto: sym=", _Symbol,
         " dir=", dir,
         " lot=", DoubleToString(volume, 2),
         " entry=", DoubleToString(price, Digits),
         " tp=", DoubleToString(tp, Digits),
         " sl=", DoubleToString(sl, Digits),
         " ticket=", IntegerToString(ticket),
         " pattern=", pattern,
         " signal_key=", signalKey);
   return(true);
}

void _ClearGalePending()
{
   g_galePendingActive = false;
   g_galePendingIsCall = false;
   g_galePendingEntryPrice = 0.0;
   g_galePendingEntryBarTime = 0;
   g_galePendingSignalTs = 0;
   g_galePendingSignalKey = "";
   g_galePendingSignalTf = "";
   g_galePendingFonte = "";
   g_galePendingLevel = 1;
}

void _StartGalePendingAfterLoss()
{
   if(!InpEnviarResultadoGaleVirtual) return;
   if(StringLen(g_pendingSignalKey) <= 0 || g_pendingSignalTs <= 0) return;

   int periodSec = (int)PeriodSeconds(_Period);
   if(periodSec <= 0) periodSec = 60;
   datetime galeBarTime = (datetime)((int)g_pendingEntryBarTime + periodSec);
   if(galeBarTime <= 0) return;

   int galeShift = iBarShift(_Symbol, _Period, galeBarTime, true);
   double galeEntry = 0.0;
   if(galeShift >= 0)
      galeEntry = iOpen(_Symbol, _Period, galeShift);
   if(galeEntry <= 0.0)
   {
      int entryShift = iBarShift(_Symbol, _Period, g_pendingEntryBarTime, true);
      if(entryShift >= 0)
         galeEntry = iClose(_Symbol, _Period, entryShift);
   }
   if(galeEntry <= 0.0)
      galeEntry = g_pendingEntryPrice;
   if(galeEntry <= 0.0) return;

   g_galePendingActive = true;
   g_galePendingIsCall = g_pendingIsCall;
   g_galePendingEntryPrice = galeEntry;
   g_galePendingEntryBarTime = galeBarTime;
   g_galePendingSignalTs = g_pendingSignalTs;
   g_galePendingSignalKey = g_pendingSignalKey;
   g_galePendingSignalTf = g_pendingSignalTf;
   g_galePendingFonte = g_pendingFonte;
   g_galePendingLevel = 1;

   if(InpLogsDetalhados)
      Print("Gale virtual 1 agendado: ", _Symbol, " ",
            (g_galePendingIsCall ? "call" : "put"),
            " signal_key=", g_galePendingSignalKey,
            " gale_bar=", TimeToString(galeBarTime, TIME_DATE|TIME_MINUTES),
            " entry=", DoubleToString(galeEntry, Digits));
}

void _ProcessPendingVirtualResult()
{
   if(!g_pendingActive) return;

   int shift = iBarShift(_Symbol, _Period, g_pendingEntryBarTime, true);
   if(shift < 0 || shift == 0) return;

   double closePrice = iClose(_Symbol, _Period, shift);
   if(closePrice <= 0.0) return;

   double entryPrice = g_pendingEntryPrice;
   if(g_pendingUseEntryBarOpen)
      entryPrice = iOpen(_Symbol, _Period, shift);
   if(entryPrice <= 0.0) return;

   double tol = MathMax(0, InpToleranciaResultadoPontos) * Point;
   double diff = (g_pendingIsCall ? (closePrice - entryPrice) : (entryPrice - closePrice));
   string resultValue = "draw";
   if(diff > tol) resultValue = "win";
   else if(diff < -tol) resultValue = "loss";

   double profitEstimate = diff / Point;
   _SendCloudSignalResult(_Symbol,
      (g_pendingIsCall ? "call" : "put"),
      g_pendingSignalTf,
      g_pendingSignalTs,
      g_pendingSignalKey,
      resultValue,
      profitEstimate,
      closePrice,
      TimeCurrent(),
      g_pendingFonte,
      false,
      0,
      false);

   if(InpLogsDetalhados)
      Print("Virtual pending fechado: ", _Symbol, " ", (g_pendingIsCall ? "call" : "put"), " result=", resultValue,
            " entry=", DoubleToString(entryPrice, Digits), " close=", DoubleToString(closePrice, Digits));

   if(resultValue == "loss")
      _StartGalePendingAfterLoss();
   else
      _ClearGalePending();

   g_skipLastResult = _ToUpper(resultValue);
   g_skipLastSymbol = _Symbol;
   g_skipLastSent = true;
   _ApplyResultToLocalScores(resultValue, g_pendingPattern, iTime(_Symbol, _Period, shift));
   _UpdateLossBlockState(resultValue);
   _SyncGlobalScoreboard();
   _RefreshChartUi();

   string closedSignalKey = g_pendingSignalKey;
   g_pendingActive = false;
   g_pendingIsCall = false;
   g_pendingEntryPrice = 0.0;
   g_pendingEntryBarTime = 0;
   g_pendingSignalTs = 0;
   g_pendingSignalKey = "";
   g_pendingSignalTf = "";
   g_pendingFonte = "";
   g_pendingPattern = "";
   g_pendingUseEntryBarOpen = false;

   // Se ainda esperava taxa para EXECUTE, cancela a espera (resultado ja foi ao painel).
   if(g_smartEntryActive && StringLen(closedSignalKey) > 0 && g_smartEntrySignalKey == closedSignalKey)
      _CancelSmartEntryPending("virtual_result_ready", Bid);
}

void _ProcessPendingGaleVirtualResult()
{
   if(!g_galePendingActive) return;
   if(!InpEnviarResultadoGaleVirtual)
   {
      _ClearGalePending();
      return;
   }

   int shift = iBarShift(_Symbol, _Period, g_galePendingEntryBarTime, true);
   if(shift < 0 || shift == 0) return;

   double closePrice = iClose(_Symbol, _Period, shift);
   if(closePrice <= 0.0) return;
   double entryPrice = g_galePendingEntryPrice;
   if(entryPrice <= 0.0)
      entryPrice = iOpen(_Symbol, _Period, shift);
   if(entryPrice <= 0.0) return;

   double tol = MathMax(0, InpToleranciaResultadoPontos) * Point;
   double diff = (g_galePendingIsCall ? (closePrice - entryPrice) : (entryPrice - closePrice));
   string resultValue = "draw";
   if(diff > tol) resultValue = "win";
   else if(diff < -tol) resultValue = "loss";

   double profitEstimate = diff / Point;
   int galeLevel = MathMax(1, g_galePendingLevel);
   bool winOnGale = (resultValue == "win");

   _SendCloudSignalResult(_Symbol,
      (g_galePendingIsCall ? "call" : "put"),
      g_galePendingSignalTf,
      g_galePendingSignalTs,
      g_galePendingSignalKey,
      resultValue,
      profitEstimate,
      closePrice,
      TimeCurrent(),
      g_galePendingFonte,
      true,
      galeLevel,
      winOnGale);

   if(InpLogsDetalhados)
      Print("Gale virtual ", galeLevel, " fechado: ", _Symbol, " ",
            (g_galePendingIsCall ? "call" : "put"),
            " result=", resultValue,
            (winOnGale ? " [WIN NO GALE]" : ""),
            " entry=", DoubleToString(entryPrice, Digits),
            " close=", DoubleToString(closePrice, Digits),
            " signal_key=", g_galePendingSignalKey);

   _ClearGalePending();
   _RefreshChartUi();
}

double _PipSizeForSymbol()
{
   if(Digits == 3 || Digits == 5) return(Point * 10.0);
   if(Digits == 2 || Digits == 4) return(Point);
   return(Point);
}

double _SmartEntryOffsetPrice()
{
   return(MathMax(0.0, g_smartEntryOffsetPips) * _PipSizeForSymbol());
}

double _SmartEntryTargetPrice(bool isCall, double candleOpen)
{
   double offset = _SmartEntryOffsetPrice();
   if(isCall)
      return(candleOpen - offset);
   return(candleOpen + offset);
}

bool _SmartEntryPriceMatched(bool isCall, double candleOpen, double currentBid)
{
   double target = _SmartEntryTargetPrice(isCall, candleOpen);
   if(isCall)
      return(currentBid <= target);
   return(currentBid >= target);
}

void _ClearSmartEntryPending()
{
   g_smartEntryActive = false;
   g_smartEntryIsCall = false;
   g_smartEntryCandleOpen = 0.0;
   g_smartEntryTargetPrice = 0.0;
   g_smartEntryDeadline = 0;
   g_smartEntrySignalTs = 0;
   g_smartEntrySignalKey = "";
   g_smartEntryTf = "";
   g_smartEntryFonte = "";
   g_smartEntryPattern = "";
   g_smartEntryBandPrice = 0.0;
   g_smartEntryLevelId = "";
   g_smartEntryTouchBarTime = 0;
   g_smartEntrySignalBarTime = 0;
   g_smartEntryPendingEntryBarTime = 0;
   g_smartEntryPendingUseEntryBarOpen = false;
   g_smartEntryAnchorPrice = 0.0;
   g_smartEntryDrawVisuals = false;
}

void _StartSmartEntryPending(string direction,
                             string pattern,
                             double bandPrice,
                             string levelId,
                             datetime signalTs,
                             string signalKey,
                             datetime touchBarTime,
                             datetime signalBarTime,
                             double signalAnchorPrice,
                             datetime pendingEntryBarTime,
                             bool pendingUseEntryBarOpen,
                             double candleOpen,
                             bool drawDefaultVisuals)
{
   string dir = _ResolveOperationalDirection(direction);
   bool isCall = (dir == "call");
   int maxWait = MathMax(0, InpEntradaInteligenteMaxWaitSeg);
   if(maxWait <= 0)
   {
      int tfSec = _CurrentTfSeconds();
      maxWait = (int)((Time[0] + tfSec) - TimeCurrent());
      if(maxWait < 5) maxWait = 5;
   }

   g_smartEntryActive = true;
   g_smartEntryIsCall = isCall;
   g_smartEntryCandleOpen = candleOpen;
   g_smartEntryTargetPrice = _SmartEntryTargetPrice(isCall, candleOpen);
   g_smartEntryDeadline = TimeCurrent() + maxWait;
   g_smartEntrySignalTs = signalTs;
   g_smartEntrySignalKey = signalKey;
   g_smartEntryTf = _GetTimeframeString();
   g_smartEntryFonte = _ResolveSignalFonte("");
   g_smartEntryPattern = pattern;
   g_smartEntryBandPrice = bandPrice;
   g_smartEntryLevelId = levelId;
   g_smartEntryTouchBarTime = touchBarTime;
   g_smartEntrySignalBarTime = signalBarTime;
   g_smartEntryPendingEntryBarTime = pendingEntryBarTime;
   g_smartEntryPendingUseEntryBarOpen = pendingUseEntryBarOpen;
   g_smartEntryAnchorPrice = signalAnchorPrice;
   g_smartEntryDrawVisuals = drawDefaultVisuals;

   if(InpLogsDetalhados)
      Print("Entrada inteligente ARM: ", _Symbol, " ", dir,
            " open=", DoubleToString(candleOpen, Digits),
            " alvo=", DoubleToString(g_smartEntryTargetPrice, Digits),
            " timeout=", IntegerToString(maxWait), "s",
            " pattern=", pattern);
}

void _ActivatePendingAfterExecute(string direction,
                                  string pattern,
                                  datetime signalTs,
                                  string signalKey,
                                  datetime pendingEntryBarTime,
                                  bool pendingUseEntryBarOpen,
                                  datetime signalBarTime)
{
   string dir = _ResolveOperationalDirection(direction);
   g_pendingActive = true;
   g_pendingIsCall = (dir == "call");
   g_pendingEntryPrice = _EntryPriceForDirection(dir);
   g_pendingEntryBarTime = pendingEntryBarTime;
   g_pendingSignalTs = signalTs;
   g_pendingSignalKey = signalKey;
   g_pendingSignalTf = _GetTimeframeString();
   g_pendingFonte = _ResolveSignalFonte("");
   g_pendingPattern = pattern;
   g_pendingUseEntryBarOpen = pendingUseEntryBarOpen;
   if(InpLogsDetalhados)
      Print("Virtual pending iniciado: ", _Symbol, " ", dir,
            " entry_bar=", TimeToString(pendingEntryBarTime, TIME_DATE|TIME_MINUTES),
            " pattern=", pattern,
            " preclose=", (pendingUseEntryBarOpen ? "true" : "false"));
}

bool _CompleteSmartEntryExecute(double executePrice)
{
   if(!g_smartEntryActive) return(false);
   string dir = (g_smartEntryIsCall ? "call" : "put");
   bool ok = _SendCloudTradeSignal(_Symbol,
                                   dir,
                                   g_smartEntryTf,
                                   g_smartEntryBandPrice,
                                   g_smartEntryLevelId,
                                   g_smartEntrySignalTs,
                                   g_smartEntrySignalKey,
                                   g_smartEntryPattern,
                                   g_smartEntryTouchBarTime,
                                   "execute",
                                   g_smartEntryCandleOpen,
                                   executePrice,
                                   g_smartEntryTargetPrice,
                                   "");
   if(!ok) return(false);

   if(InpAtivarScalper)
      _TryOpenScalperTrade(dir, g_smartEntrySignalKey, g_smartEntryPattern);

   // Visuals/pending ja iniciados no ARM; so reenvia EXECUTE ao Copy Trader.
   if(g_smartEntryDrawVisuals && !g_pendingActive)
   {
      int signalShift = iBarShift(_Symbol, _Period, g_smartEntrySignalBarTime, true);
      double anchor = g_smartEntryAnchorPrice;
      if(signalShift >= 0 && signalShift < Bars)
         anchor = (dir == "call" ? Low[signalShift] : High[signalShift]);
      _DrawSignalArrow(dir, g_smartEntrySignalBarTime, anchor);
      _DrawPatternLabel(dir, g_smartEntryPattern, g_smartEntrySignalBarTime, anchor);
   }

   if(!g_pendingActive)
   {
      _ActivatePendingAfterExecute(dir,
                                   g_smartEntryPattern,
                                   g_smartEntrySignalTs,
                                   g_smartEntrySignalKey,
                                   g_smartEntryPendingEntryBarTime,
                                   g_smartEntryPendingUseEntryBarOpen,
                                   g_smartEntrySignalBarTime);
   }
   else if(InpLogsDetalhados)
      Print("Entrada inteligente EXECUTE: pending virtual ja ativo desde o ARM. signal_key=", g_smartEntrySignalKey);

   if(InpLogsDetalhados)
      Print("Entrada inteligente EXECUTE: ", _Symbol, " ", dir,
            " px=", DoubleToString(executePrice, Digits),
            " alvo=", DoubleToString(g_smartEntryTargetPrice, Digits),
            " signal_key=", g_smartEntrySignalKey);
   _ClearSmartEntryPending();
   _RefreshChartUi();
   return(true);
}

bool _CancelSmartEntryPending(string reason, double lastPrice)
{
   if(!g_smartEntryActive) return(false);
   string dir = (g_smartEntryIsCall ? "call" : "put");
   bool ok = _SendCloudTradeSignal(_Symbol,
                                   dir,
                                   g_smartEntryTf,
                                   g_smartEntryBandPrice,
                                   g_smartEntryLevelId,
                                   g_smartEntrySignalTs,
                                   g_smartEntrySignalKey,
                                   g_smartEntryPattern,
                                   g_smartEntryTouchBarTime,
                                   "cancel",
                                   g_smartEntryCandleOpen,
                                   lastPrice,
                                   g_smartEntryTargetPrice,
                                   reason);
   if(InpLogsDetalhados)
      Print("Entrada inteligente CANCELADA: ", _Symbol, " ", dir,
            " motivo=", reason,
            " open=", DoubleToString(g_smartEntryCandleOpen, Digits),
            " alvo=", DoubleToString(g_smartEntryTargetPrice, Digits),
            (lastPrice > 0.0 ? " ultimo=" + DoubleToString(lastPrice, Digits) : ""));
   _ClearSmartEntryPending();
   _RefreshChartUi();
   return(ok);
}

void _ProcessSmartEntryPending()
{
   if(!g_smartEntryActive) return;
   double bid = Bid;
   if(bid <= 0.0) return;

   if(_SmartEntryPriceMatched(g_smartEntryIsCall, g_smartEntryCandleOpen, bid))
   {
      _CompleteSmartEntryExecute(bid);
      return;
   }

   if(g_smartEntryDeadline > 0 && TimeCurrent() >= g_smartEntryDeadline)
      _CancelSmartEntryPending("smart_entry_timeout", bid);
}

bool _SendCloudTradeSignal(string symbol,
                           string direction,
                           string timeframe,
                           double bandPrice,
                           string levelId,
                           datetime signalTs,
                           string signalKey,
                           string pattern,
                           datetime touchBarTime,
                           string action,
                           double candleOpen,
                           double triggerPrice,
                           double targetPrice,
                           string cancelReason)
{
   if(IsTesting()) return(false);
   string sym = _NormalizeSymbol(symbol);
   string dir = _NormalizeDirection(direction);
   string tf = _NormalizeTf(timeframe);
   string fonte = _ResolveSignalFonte("");
   string act = _ToLower(StringTrimLeft(StringTrimRight(action)));
   if(StringLen(tf) == 0) tf = _GetTimeframeString();
   if(dir == "unknown") return(false);
   if(StringLen(act) == 0) act = "execute";

   string json = "{";
   if(StringLen(StringTrimLeft(StringTrimRight(InpIdRobo))) > 0)
      json += "\"robot_id\":\"" + InpIdRobo + "\",";
   json += "\"symbol\":\"" + sym + "\"";
   json += ",\"direction\":\"" + dir + "\"";
   json += ",\"timeframe\":\"" + tf + "\"";
   json += ",\"timestamp\":" + IntegerToString((int)signalTs);
   json += ",\"action\":\"" + act + "\"";
   json += ",\"fonte\":\"" + fonte + "\"";
   json += ",\"source\":\"metatrader\"";
   json += ",\"event\":\"signal\"";
   json += ",\"signal_key\":\"" + signalKey + "\"";
   if(bandPrice > 0.0)
      json += ",\"level_price\":" + DoubleToString(bandPrice, Digits);
   if(StringLen(levelId) > 0)
      json += ",\"level_id\":\"" + levelId + "\"";
   if(StringLen(pattern) > 0)
      json += ",\"pattern\":\"" + pattern + "\"";
   if(touchBarTime > 0)
      json += ",\"touch_bar_ts\":" + IntegerToString((int)touchBarTime);
   if(candleOpen > 0.0)
      json += ",\"candle_open\":" + DoubleToString(candleOpen, Digits);
   if(triggerPrice > 0.0)
      json += ",\"trigger_price\":" + DoubleToString(triggerPrice, Digits);
   if(targetPrice > 0.0)
      json += ",\"target_price\":" + DoubleToString(targetPrice, Digits);
   if(StringLen(cancelReason) > 0)
      json += ",\"cancel_reason\":\"" + cancelReason + "\"";
   if(act == "execute" || act == "arm")
      json += ",\"level_disarmed\":true";
   json += "}";

   string response = "";
   int status = 0;
   string reqLabel = "Sinal";
   if(act == "arm") reqLabel = "ARM";
   else if(act == "cancel") reqLabel = "Cancel";
   bool ok = _PostSignalJson(json, reqLabel, response, status);
   if(ok && (act == "execute" || act == "arm"))
   {
      Print("Sinal ", act, " (", sym, " ", dir, ") fonte=", fonte, " signal_key=", signalKey, " pattern=", pattern);
      if(act == "execute")
         _NotifySignal(sym, dir, tf);
   }
   return(ok);
}

bool _SendCloudExecuteSignal(string symbol, string direction, string timeframe, double bandPrice, string levelId, datetime signalTs, string signalKey, string pattern, datetime touchBarTime)
{
   double candleOpen = Open[0];
   if(candleOpen <= 0.0) candleOpen = 0.0;
   return(_SendCloudTradeSignal(symbol, direction, timeframe, bandPrice, levelId, signalTs, signalKey, pattern, touchBarTime, "execute", candleOpen, 0.0, 0.0, ""));
}

bool _SendCloudSignalResult(string symbol, string direction, string timeframe, datetime signalTs, string signalKey, string resultValue, double profitEstimate, double closePrice, datetime resolvedTs, string fonte, bool isGale, int galeLevel, bool winOnGale)
{
   if(IsTesting()) return(false);
   string sym = _NormalizeSymbol(symbol);
   string dir = _NormalizeDirection(direction);
   string tf = _NormalizeTf(timeframe);
   if(StringLen(tf) == 0) tf = _GetTimeframeString();
   string resultNorm = _ToLower(StringTrimLeft(StringTrimRight(resultValue)));
   if(resultNorm != "win" && resultNorm != "loss" && resultNorm != "draw" && resultNorm != "unknown")
      resultNorm = "unknown";
   if(StringLen(signalKey) == 0 || signalTs <= 0) return(false);

   int galeLvl = 0;
   if(isGale)
      galeLvl = MathMax(1, galeLevel);
   bool winGale = (isGale && winOnGale && resultNorm == "win");
   if(_WasSignalResultSent(signalKey, resultNorm, galeLvl)) return(true);

   string resultLabel = "DRAW";
   if(resultNorm == "win")
   {
      if(winGale)
         resultLabel = "WIN (Gale " + IntegerToString(galeLvl) + ")";
      else
         resultLabel = "WIN";
   }
   else if(resultNorm == "loss")
   {
      if(isGale)
         resultLabel = "LOSS (Gale " + IntegerToString(galeLvl) + ")";
      else
         resultLabel = "LOSS";
   }
   else if(resultNorm == "unknown")
      resultLabel = "UNKNOWN";

   string json = "{";
   if(StringLen(StringTrimLeft(StringTrimRight(InpIdRobo))) > 0)
      json += "\"robot_id\":\"" + InpIdRobo + "\",";
   json += "\"symbol\":\"" + sym + "\"";
   json += ",\"direction\":\"" + dir + "\"";
   json += ",\"timeframe\":\"" + tf + "\"";
   json += ",\"timestamp\":" + IntegerToString((int)signalTs);
   json += ",\"event\":\"signal_result\"";
   json += ",\"signal_key\":\"" + signalKey + "\"";
   json += ",\"result\":\"" + resultNorm + "\"";
   json += ",\"effective_result\":\"" + resultNorm + "\"";
   json += ",\"result_label\":\"" + resultLabel + "\"";
   json += ",\"profit_estimate\":" + DoubleToString(profitEstimate, 2);
   json += ",\"close_price\":" + DoubleToString(closePrice, Digits);
   json += ",\"resolved_ts\":" + IntegerToString((int)resolvedTs);
   json += ",\"fonte\":\"" + _ResolveSignalFonte(fonte) + "\"";
   json += ",\"source\":\"metatrader\"";
   if(isGale)
   {
      json += ",\"is_gale\":true";
      json += ",\"gale_level\":" + IntegerToString(galeLvl);
      json += ",\"gale_step\":" + IntegerToString(galeLvl);
      json += ",\"result_stage\":\"gale\"";
      if(winGale)
         json += ",\"win_on_gale\":true";
      else
         json += ",\"win_on_gale\":false";
      if(winGale)
         json += ",\"status\":\"fechado / win (gale " + IntegerToString(galeLvl) + ")\"";
      else
         json += ",\"status\":\"fechado / " + resultNorm + " (gale " + IntegerToString(galeLvl) + ")\"";
   }
   else
   {
      json += ",\"is_gale\":false";
      json += ",\"win_on_gale\":false";
      json += ",\"gale_level\":0";
      json += ",\"gale_step\":0";
      json += ",\"result_stage\":\"entry\"";
      json += ",\"status\":\"fechado / " + resultNorm + "\"";
   }
   json += "}";

   string response = "";
   int status = 0;
   string reqLabel = "Resultado";
   if(isGale) reqLabel = "Resultado Gale";
   bool ok = _PostSignalJson(json, reqLabel, response, status);
   if(ok)
   {
      _MarkSignalResultSent(signalKey, resultNorm, resolvedTs, galeLvl);
      if(isGale && winGale)
         Print("Resultado enviado signal_key=", signalKey, " result=", resultNorm, " [WIN NO GALE]");
      else if(isGale)
         Print("Resultado enviado signal_key=", signalKey, " result=", resultNorm, " [GALE]");
      else
         Print("Resultado enviado signal_key=", signalKey, " result=", resultNorm);
   }
   return(ok);
}

bool _PostSignalJson(string json, string requestLabel, string &responseText, int &statusCode)
{
   if(IsTesting())
   {
      responseText = "backtest_mode";
      statusCode = 0;
      return(false);
   }
   char data[];
   char result[];
   string result_headers;

   int len = StringLen(json);
   ArrayResize(data, len);
   for(int i=0; i<len; i++) data[i] = (char)StringGetCharacter(json, i);

   string headers = "Content-Type: application/json\r\n";
   headers += "Accept: application/json\r\n";
   headers += "Authorization: Bearer " + InpTokenBearer + "\r\n";
   if(StringLen(StringTrimLeft(StringTrimRight(InpIdRobo))) > 0)
      headers += "X-Robot-Id: " + InpIdRobo + "\r\n";
   headers += "X-Client: mt4-bollinger-candles-bridge\r\n";

   if(InpLogsVerbosos) Print(requestLabel, " HTTP req: url=", InpUrlApi, " json=", json);
   ResetLastError();
   statusCode = WebRequest("POST", InpUrlApi, headers, 3000, data, result, result_headers);
   responseText = CharArrayToString(result);

   if(statusCode == -1)
   {
      int err = GetLastError();
      if(err == 4060)
         Print("URL nao autorizada. Adicione 'https://gcsoftwares.com' em Ferramentas -> Opcoes -> Experts -> Permitir WebRequest.");
      else
         Print("Falha ao enviar WebRequest. Codigo: ", err);
      return(false);
   }

   if(statusCode >= 200 && statusCode < 300)
   {
      if(InpLogsVerbosos) Print(requestLabel, " HTTP OK ", statusCode, " resp: ", responseText);
      return(true);
   }

   Print(requestLabel, " HTTP FAIL ", statusCode, ". Resposta: ", responseText);
   return(false);
}

void _NotifySignal(string symbol, string direction, string timeframe)
{
   string dirUp = _ToUpper(StringTrimLeft(StringTrimRight(direction)));
   double price = _EntryPriceForDirection(direction);
   string msg = "SINAL " + dirUp + " " + symbol + " " + timeframe + " preco=" + DoubleToString(price, Digits);
   if(InpAlertaPopup)
      Alert(msg);
   if(InpAlertaSonoro)
   {
      string snd = StringTrimLeft(StringTrimRight(InpArquivoSom));
      if(StringLen(snd) == 0) snd = "alert.wav";
      PlaySound(snd);
   }
}

string _ToUpper(string s)
{
   int n = StringLen(s);
   for(int i=0; i<n; i++)
   {
      int c = StringGetCharacter(s, i);
      if(c >= 97 && c <= 122) StringSetCharacter(s, i, (ushort)(c - 32));
   }
   return(s);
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

string _NormalizeSymbol(string s)
{
   string t = _ToUpper(s);
   StringReplace(t, "/", "");
   StringReplace(t, "-", "");
   StringReplace(t, "_", "");
   StringReplace(t, ".", "");
   StringReplace(t, " ", "");
   return(t);
}

string _NormalizeDirection(string direction)
{
   string d = _ToUpper(StringTrimLeft(StringTrimRight(direction)));
   if(d == "CALL" || d == "BUY" || d == "UP") return("call");
   if(d == "PUT" || d == "SELL" || d == "DOWN") return("put");
   return("unknown");
}

string _ResolveOperationalDirection(string direction)
{
   string dir = _NormalizeDirection(direction);
   if(!g_invertSignalDirection) return(dir);
   if(dir == "call") return("put");
   if(dir == "put") return("call");
   return("unknown");
}

string _ResolveSignalFonte(string fonteOverride)
{
   string fonte = StringTrimLeft(StringTrimRight(fonteOverride));
   if(StringLen(fonte) == 0) fonte = StringTrimLeft(StringTrimRight(InpFonteSinal));
   if(StringLen(fonte) == 0) fonte = "bollinger";
   return(fonte);
}

string _ToHex2(int v)
{
   string hex = "0123456789ABCDEF";
   int hi = (v >> 4) & 15;
   int lo = v & 15;
   return(StringSubstr(hex, hi, 1) + StringSubstr(hex, lo, 1));
}

string _SignalHashSuffix(string seed)
{
   int h = 0;
   for(int i=0; i<StringLen(seed); i++)
   {
      int c = StringGetCharacter(seed, i);
      h = (int)(((h * 131) + c) % 16777215);
   }
   string out = _ToHex2((h >> 16) & 255) + _ToHex2((h >> 8) & 255) + _ToHex2(h & 255);
   return(_ToLower(out));
}

string _BuildSignalKey(string symbol, string direction, string timeframe, datetime signalTs, string levelId, int levelIndex, double levelPrice)
{
   string sym = _ToLower(_NormalizeSymbol(symbol));
   if(StringLen(sym) == 0) sym = _ToLower(_NormalizeSymbol(_Symbol));
   string dir = _NormalizeDirection(direction);
   string tf = _ToLower(_NormalizeTf(timeframe));
   if(StringLen(tf) == 0) tf = _ToLower(_GetTimeframeString());
   string seed = sym + "|" + dir + "|" + tf + "|" + IntegerToString((int)signalTs) + "|" + levelId + "|" + IntegerToString(levelIndex) + "|" + DoubleToString(levelPrice, Digits);
   return("sig_" + sym + "_" + dir + "_" + tf + "_" + IntegerToString((int)signalTs) + "_" + _SignalHashSuffix(seed));
}

string _SignalResultSentKey(string signalKey, string result, int galeLevel)
{
   string safeSignalKey = "";
   for(int i=0; i<StringLen(signalKey); i++)
   {
      int c = StringGetCharacter(signalKey, i);
      bool ok = ((c >= 48 && c <= 57) || (c >= 65 && c <= 90) || (c >= 97 && c <= 122) || c == 95);
      safeSignalKey += (ok ? StringSubstr(signalKey, i, 1) : "_");
   }
   if(StringLen(safeSignalKey) == 0) safeSignalKey = "empty";
   string rid = StringTrimLeft(StringTrimRight(InpIdRobo));
   if(StringLen(rid) == 0) rid = "robot";
   string key = "GC_SIG_RESULT_" + rid + "_" + safeSignalKey + "_" + _ToUpper(result);
   if(galeLevel > 0)
      key += "_G" + IntegerToString(galeLevel);
   return(key);
}

bool _WasSignalResultSent(string signalKey, string result, int galeLevel)
{
   string k = _SignalResultSentKey(signalKey, result, galeLevel);
   return(GlobalVariableCheck(k) && GlobalVariableGet(k) > 0.0);
}

void _MarkSignalResultSent(string signalKey, string result, datetime at, int galeLevel)
{
   GlobalVariableSet(_SignalResultSentKey(signalKey, result, galeLevel), double(at));
}

string _GetTimeframeString()
{
   switch(Period())
   {
      case PERIOD_M1:  return("M1");
      case PERIOD_M5:  return("M5");
      case PERIOD_M15: return("M15");
      case PERIOD_M30: return("M30");
      case PERIOD_H1:  return("H1");
      case PERIOD_H4:  return("H4");
      case PERIOD_D1:  return("D1");
      case PERIOD_W1:  return("W1");
      case PERIOD_MN1: return("MN1");
      default:         return("M" + IntegerToString(Period()));
   }
}

string _NormalizeTf(string tf)
{
   string t = _ToUpper(StringTrimLeft(StringTrimRight(tf)));
   if(t == "") return("");
   if(t == "1") return("M1");
   if(t == "5") return("M5");
   if(t == "15") return("M15");
   if(t == "30") return("M30");
   if(t == "60") return("H1");
   if(t == "240") return("H4");
   if(t == "1440") return("D1");
   if(t == "10080") return("W1");
   if(t == "43200") return("MN1");
   if(t == "M1" || t == "M5" || t == "M15" || t == "M30" || t == "H1" || t == "H4" || t == "D1" || t == "W1" || t == "MN1") return(t);
   return("");
}
