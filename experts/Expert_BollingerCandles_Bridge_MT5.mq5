#property copyright "Copyright 2026, GC Softwares"
#property link      "https://gcsoftwares.com"
#property version   "1.01"
#property strict
#property description "Port MT5 do Expert_BollingerCandles_Bridge"

#include <Trade/Trade.mqh>

enum ENUM_BB_SIGNAL_MODE
{
   BB_SIGNAL_TOUCH_RSI = 0,
   BB_SIGNAL_TOUCH_PATTERN = 1,
   BB_SIGNAL_TOUCH_RSI_PATTERN = 2
};

enum ENUM_BB_FILTER_PRESET
{
   BB_FILTER_PRESET_M15 = 0,
   BB_FILTER_PRESET_M5 = 1
};

enum ENUM_BB_SCALPER_OPPOSITE_SIGNAL_MODE
{
   BB_SCALPER_OPPOSITE_IGNORE = 0,
   BB_SCALPER_OPPOSITE_REVERSE = 1,
   BB_SCALPER_OPPOSITE_KEEP_ALL = 2
};

#define BB_EVENT_FORCE_SCORE_REFRESH 1
#define BB_EVENT_FORCE_CONFIG_REFRESH 2
#define BB_PATTERN_SCORE_COUNT 12
#define BB_SKIP_WAIT_LOSS 0
#define BB_SKIP_SEND_NEXT 1
#define BB_BANDS_MODE_MAIN 0
#define BB_BANDS_MODE_UPPER 1
#define BB_BANDS_MODE_LOWER 2
#define BB_SCALPER_MAGIC 260607
#define BB_SERIES_REFRESH_MS 250
#define BB_UI_REFRESH_MS 1000
#define BB_SCORE_HEARTBEAT_MS 5000
#define BB_GLOBAL_SCORE_CACHE_MS 1000
#define BB_UI_CLICK_GUARD_MS 350

input group "Conexao e Painel"
input(name="URL da API | Endereco para envio dos sinais ao painel") string InpApiUrl = "https://gcsoftwares.com/api/signals";
input(name="Token Bearer | Chave de autenticacao da API") string InpBearerToken = "wcClv0vHJmGSXTuDBJOAJXMj7EKg0lDP9kVwKzu9KUAGp4o3IyjBGhXjWgGG66oC";
input(name="ID do robo | Identificador deste robo no painel") string InpRobotId = "demo";
input(name="Fonte do sinal | Nome da estrategia enviado ao painel") string InpSignalFonte = "bollinger";
input(name="Logs detalhados | Mostra eventos e acoes no Diario") bool InpEnableLog = true;
input(name="Logs verbosos | Mostra detalhes extras dos sinais") bool InpVerboseSignals = true;
input(name="Enviar sinal ao painel | Ativa envio do sinal e do resultado") bool InpEnviarSinalPainel = true;
input(name="Resultado gale virtual | Apos LOSS, avalia a proxima vela como Gale 1 e envia ao painel") bool InpEnviarResultadoGaleVirtual = true;

input group "Alertas"
input(name="Alerta pop-up | Mostra aviso na tela do terminal") bool InpEnableSignalAlert = true;
input(name="Alerta sonoro | Toca um som quando surgir sinal") bool InpEnableSignalSound = true;
input(name="Arquivo de som | Nome do arquivo WAV do alerta") string InpSignalSoundFile = "alert.wav";

input group "Interface e Painel"
input(name="Exibir painel no grafico | Mostra botoes, status e controles") bool InpEnableChartUi = true;
input(name="Modo painel mestre | Um grafico controla a UI completa e os outros mostram placar") bool InpEnableMasterUiMode = false;
input(name="Este grafico e o painel mestre | Usa este grafico como painel principal") bool InpThisChartIsMasterUi = false;
input(name="Canto do painel | 0 sup. esq. | 1 sup. dir. | 2 inf. esq. | 3 inf. dir.") int InpUiCorner = 0;
input(name="Posicao X do painel | Distancia horizontal a partir do canto") int InpUiX = 10;
input(name="Posicao Y do painel | Distancia vertical a partir do canto") int InpUiY = 20;
input(name="Largura base dos botoes | Tamanho horizontal do painel") int InpUiButtonW = 150;
input(name="Altura base dos botoes | Tamanho vertical do painel") int InpUiButtonH = 22;
input(name="Exibir placares | Mostra placar do ativo e placar geral") bool InpEnableScorePanel = true;

input group "Bandas de Bollinger e Visual"
input(name="Periodo das bandas | Quantidade de candles usada no calculo da Bollinger") int InpBollingerPeriod = 20;
input(name="Desvio das bandas | Largura das bandas: maior = mais abertas") double InpBollingerDeviation = 2.0;
input(name="Deslocamento das bandas | Move o desenho das bandas para frente ou para tras") int InpBollingerShift = 0;
input(name="Preco aplicado nas bandas | Preco usado no calculo da Bollinger") ENUM_APPLIED_PRICE InpBollingerAppliedPrice = PRICE_CLOSE;
input(name="Desenhar bandas no grafico | Mostra as linhas da Bollinger") bool InpDrawBollingerBands = true;
input(name="Quantidade de candles desenhados | Historico visual das bandas") int InpDrawBandsBars = 800;
input(name="Cor da banda superior | Linha de sobrecompra visual") color InpUpperBandColor = clrTomato;
input(name="Cor da banda central | Linha media da Bollinger") color InpMiddleBandColor = clrSilver;
input(name="Cor da banda inferior | Linha de sobrevenda visual") color InpLowerBandColor = clrDeepSkyBlue;
input(name="Espessura das bandas | Largura das linhas da Bollinger") int InpBandLineWidth = 1;
input(name="Desenhar setas dos sinais | Marca entradas confirmadas no grafico") bool InpDrawSignalArrows = true;
input(name="Cor da seta de compra | Cor visual do sinal CALL") color InpCallArrowColor = clrLime;
input(name="Cor da seta de venda | Cor visual do sinal PUT") color InpPutArrowColor = clrRed;
input(name="Codigo da seta de compra | Codigo Wingdings do CALL") int InpArrowCodeCall = 233;
input(name="Codigo da seta de venda | Codigo Wingdings do PUT") int InpArrowCodePut = 234;
input(name="Distancia da seta | Espaco em pontos em relacao ao candle") int InpArrowOffsetPoints = 12;
input(name="Mostrar nome do padrao | Escreve o padrao no grafico") bool InpDrawPatternLabels = true;
input(name="Distancia do nome do padrao | Espaco em pontos em relacao ao candle") int InpPatternLabelOffsetPoints = 22;
input(name="Desenhar marcadores de toque | Marca onde houve toque na banda") bool InpDrawTouchMarkers = true;
input(name="Cor do toque na banda inferior | Marcador visual de compra") color InpTouchLowerColor = clrAqua;
input(name="Cor do toque na banda superior | Marcador visual de venda") color InpTouchUpperColor = clrOrangeRed;
input(name="Codigo do marcador inferior | Codigo Wingdings do toque na banda baixa") int InpTouchMarkerCodeLower = 159;
input(name="Codigo do marcador superior | Codigo Wingdings do toque na banda alta") int InpTouchMarkerCodeUpper = 159;
input(name="Distancia do marcador de toque | Espaco em pontos em relacao ao candle") int InpTouchMarkerOffsetPoints = 6;
input(name="Reconstruir historico ao iniciar | Redesenha sinais antigos no grafico") bool InpBackfillVisualsOnInit = true;
input(name="Quantidade de candles do historico | Limite do backfill visual") int InpBackfillVisualBars = 800;

input group "Sinais e Filtros"
input(name="Modo de entrada | Toque + RSI | Toque + Padrao | Toque + RSI + Padrao") ENUM_BB_SIGNAL_MODE InpSignalMode = BB_SIGNAL_TOUCH_RSI_PATTERN;
input(name="Inverter sinal base | Onde seria compra gera venda e vice-versa") bool InpInvertSignalDirection = false;
input(name="Preset de filtros | Carrega configuracao pronta para M15 ou M5") ENUM_BB_FILTER_PRESET InpFilterPreset = BB_FILTER_PRESET_M5;
input(name="Tolerancia de proximidade da banda | Aceita quase toque sem encostar exato, em pontos") int InpBandNearTolerancePoints = 8;
input(name="Penetracao minima na banda | Exige invasao real da banda antes do sinal, em pontos") int InpBandMinPenetrationPoints = 2;
input(name="Exigir fechamento dentro da banda | So valida se o candle fechar do lado interno") bool InpRequireCloseInsideBand = true;
input(name="Memoria do toque | Quantos candles ainda podem aproveitar o ultimo toque") int InpTouchMemoryBars = 2;
input(name="Cooldown entre sinais | Evita sinais muito proximos no mesmo ativo") bool InpEnableSignalCooldown = true;
input(name="Tempo minimo entre sinais do mesmo ativo | Espera em minutos") int InpMinMinutesBetweenSignals = 20;
input(name="Usar filtro RSI | So libera compra na sobrevenda e venda na sobrecompra") bool InpUseRsiFilter = true;
input(name="Periodo do RSI | Quantidade de candles usada no calculo do RSI") int InpRsiPeriod = 19;
input(name="RSI de sobrevenda | Abaixo deste valor libera compras") double InpRsiOversold = 28.0;
input(name="RSI de sobrecompra | Acima deste valor libera vendas") double InpRsiOverbought = 72.0;
input(name="Usar filtro EMA de tendencia | Filtra entradas contra a direcao da tendencia") bool InpUseEmaTrendFilter = true;
input(name="Periodo da EMA rapida | Base da comparacao de tendencia") int InpTrendFastEmaPeriod = 21;
input(name="Periodo da EMA lenta | EMA principal da tendencia") int InpTrendSlowEmaPeriod = 50;
input(name="Candles para medir a inclinacao da tendencia | Lookback do filtro EMA") int InpTrendSlopeLookback = 40;
input(name="Separacao minima entre EMAs | Distancia minima em pontos para validar tendencia") double InpTrendMinSeparationPoints = 8.0;

input group "Padroes Candlestick"
input(name="Usar Engolfo de Alta | Ativa este padrao de reversao compradora") bool InpEnableBullishEngulfing = true;
input(name="Usar Engolfo de Baixa | Ativa este padrao de reversao vendedora") bool InpEnableBearishEngulfing = true;
input(name="Usar Harami de Alta | Ativa este padrao de reversao compradora") bool InpEnableHaramiAlta = false;
input(name="Usar Harami de Baixa | Ativa este padrao de reversao vendedora") bool InpEnableHaramiBaixa = false;
input(name="Usar Martelo | Ativa este padrao de reversao compradora") bool InpEnableHammer = true;
input(name="Usar Estrela Cadente | Ativa este padrao de reversao vendedora") bool InpEnableShootingStar = true;
input(name="Usar Doji | Ativa leitura de indecisao como padrao") bool InpEnableDoji = false;
input(name="Usar Linha Perfurante | Ativa este padrao comprador") bool InpEnablePiercingLine = true;
input(name="Usar Nuvem Negra | Ativa este padrao vendedor") bool InpEnableDarkCloudCover = true;
input(name="Usar Estrela da Manha | Ativa este padrao comprador") bool InpEnableMorningStar = true;
input(name="Usar Estrela da Noite | Ativa este padrao vendedor") bool InpEnableEveningStar = true;
input(name="Corpo minimo do candle | Tamanho minimo em pontos para considerar o padrao") double InpMinBodyPoints = 8.0;
input(name="Corpo maximo do Doji | Limite em pontos para classificar como doji") double InpDojiMaxBodyPoints = 3.0;
input(name="Relacao minima da sombra do martelo | Tamanho da cauda em relacao ao corpo") double InpHammerShadowBodyRatio = 2.0;
input(name="Pavio oposto maximo | Percentual do corpo aceito em martelo e estrela") double InpOppositeShadowMaxBodyRatio = 0.20;

input group "Ciclo e Pre-Close"
input(name="Tolerancia do resultado | Margem em pontos para considerar empate (draw)") int InpResultTolerancePoints = 0;
input(name="Pre-close | Segundos antes do fechamento da vela para antecipar o sinal") int InpPreCloseLeadSeconds = 5;
input(name="Confirmar pela cor da proxima vela | So envia se a vela seguinte fechar a favor") bool InpConfirmNextCandleColor = true;
input(name="Skip loss | Ignora sinais ate sair um resultado LOSS") bool InpEnableSkipUntilLossCycle = true;
input(name="Salvar relatorio no backtest | Gera TXT com wins/losses por data e por ano") bool InpSaveBacktestReportTxt = true;
input(name="Bloquear apos sequencia de losses | Pausa sinais depois de varias perdas") bool InpEnableLossStreakBlock = true;
input(name="Quantidade de losses para bloquear | Limite da sequencia de perdas") int InpLossStreakThreshold = 2;
input(name="Quantidade de sinais a bloquear | Proximos sinais ignorados apos o limite") int InpBlockNextSignalsCount = 3;

input group "Filtro de Noticias"
input(name="Usar filtro de noticias | Bloqueia EUR e USD com impacto 3 estrelas") bool InpEnableNewsFilter = true;
input(name="Minutos antes da noticia | Tempo de bloqueio antes do evento") int InpNewsBlockBeforeMinutes = 10;
input(name="Minutos depois da noticia | Tempo de bloqueio depois do evento") int InpNewsBlockAfterMinutes = 10;

input group "Scalper"
input(name="Ativar modo scalper | Permite abrir ordens reais pelo EA") bool InpEnableScalperMode = true;
input(name="Take profit do scalper | Alvo em pontos") int InpScalperTakeProfitPoints = 800;
input(name="Stop loss do scalper | Risco em pontos") int InpScalperStopLossPoints = 500;
input(name="Calcular lote automatico por valor em USD | Ajusta o lote conforme o risco alvo") bool InpScalperAutoLotByMoney = true;
input(name="Lote base do scalper | Usado quando o calculo automatico estiver desligado") double InpScalperLots = 0.01;
input(name="Alvo financeiro em USD | Referencia do ganho esperado") double InpScalperTakeProfitUsd = 12.0;
input(name="Risco financeiro em USD | Referencia da perda maxima desejada") double InpScalperStopLossUsd = 4.0;
input(name="Usar ATR no take profit | Calcula o alvo com volatilidade") bool InpScalperUseAtrTakeProfit = false;
input(name="Usar ATR no stop loss | Calcula o stop com volatilidade") bool InpScalperUseAtrStopLoss = false;
input(name="Periodo do ATR | Quantidade de candles usada no ATR") int InpScalperAtrPeriod = 14;
input(name="Multiplicador do ATR no take profit | Fator aplicado ao ATR") double InpScalperAtrTakeProfitMultiplier = 2.5;
input(name="Multiplicador do ATR no stop loss | Fator aplicado ao ATR") double InpScalperAtrStopLossMultiplier = 1.5;
input(name="Ativar ordem runner extra | Abre segunda ordem com break even e trailing") bool InpEnableScalperRunnerOrder = false;
input(name="Break even do runner | Pontos para mover o stop para zero a zero") int InpScalperRunnerBreakEvenPoints = 100;
input(name="Passo do trailing do runner | Distancia em pontos para acompanhar o preco") int InpScalperRunnerTrailStepPoints = 100;
input(name="Sinal com ordem aberta | Ignorar | Reverter | Empilhar ordens") ENUM_BB_SCALPER_OPPOSITE_SIGNAL_MODE InpScalperOppositeSignalMode = BB_SCALPER_OPPOSITE_REVERSE;
input(name="Inverter direcao do TP/SL | Onde seria compra abre venda e vice-versa") bool InpScalperInvertDirection = false;
input(name="Ativar gestao Soros/Gale no scalper | Progressao no lote das operacoes reais") bool InpEnableScalperSorosGale = false;
input(name="Niveis da gestao Soros/Gale | Quantidade maxima de gales") int InpScalperSorosGaleLevels = 3;
input(name="Recuperacao SG em uma mao | Recupera cada nivel em uma operacao ao inves de duas") bool InpScalperSorosGaleSingleHandRecovery = false;

input group "WhatsApp Soros/Gale"
input(name="Ativar avisos WhatsApp | Envia mensagens de abertura, fechamento e gestao SG") bool InpEnableWhatsappNotify = false;
input(name="URL da API WhatsApp | Endpoint Z-API ou proxy de envio") string InpWhatsappApiUrl = "https://gcsoftwares.com/api/zapi/send";
input(name="Metodo HTTP | POST ou GET para envio da mensagem") string InpWhatsappHttpMethod = "POST";
input(name="Numeros WhatsApp | Lista separada por virgula, ex: 5599999999999,5511999999999") string InpWhatsappNumbers = "";
input(name="Timeout HTTP ms | Tempo maximo de espera do envio") int InpWhatsappTimeoutMs = 5000;
input(name="Avisar abertura de ordem | Envia motivo, alvo e nivel/mao SG") bool InpWhatsappNotifyOnOpen = true;
input(name="Avisar fechamento TP/SL | Envia resultado, sessao do nivel e proximo lote") bool InpWhatsappNotifyOnClose = true;
input(name="Avisar avanco de nivel/mao SG | Envia quando subir nivel ou mao apos fechamento") bool InpWhatsappNotifyOnMgmtChange = true;


#define Time  g_Time
#define Open  g_Open
#define High  g_High
#define Low   g_Low
#define Close g_Close

int      g_Bars = 0;
double   g_Point = 0.0;
datetime g_Time[];
double   g_Open[];
double   g_High[];
double   g_Low[];
double   g_Close[];
CTrade   g_trade;

int      g_bandsHandle = INVALID_HANDLE;
int      g_bandsPeriodCache = -1;
double   g_bandsDeviationCache = -1.0;
int      g_bandsShiftCache = 0;
int      g_bandsAppliedPriceCache = -1;

int      g_rsiHandle = INVALID_HANDLE;
int      g_rsiPeriodCache = -1;
int      g_rsiAppliedPriceCache = -1;
int      g_rsiTimeframeCache = -1;

int      g_atrHandle = INVALID_HANDLE;
int      g_atrPeriodCache = -1;

#define BB_MT5_MA_CACHE_SIZE 8
int      g_maHandles[BB_MT5_MA_CACHE_SIZE];
int      g_maPeriodsCache[BB_MT5_MA_CACHE_SIZE];
int      g_maShiftsCache[BB_MT5_MA_CACHE_SIZE];
int      g_maMethodsCache[BB_MT5_MA_CACHE_SIZE];
int      g_maAppliedPriceCache[BB_MT5_MA_CACHE_SIZE];

void _InitCompatCaches()
{
   for(int i = 0; i < BB_MT5_MA_CACHE_SIZE; i++)
   {
      g_maHandles[i] = INVALID_HANDLE;
      g_maPeriodsCache[i] = -1;
      g_maShiftsCache[i] = -1;
      g_maMethodsCache[i] = -1;
      g_maAppliedPriceCache[i] = -1;
   }
}

void _ReleaseCompatHandles()
{
   if(g_bandsHandle != INVALID_HANDLE)
   {
      IndicatorRelease(g_bandsHandle);
      g_bandsHandle = INVALID_HANDLE;
   }
   if(g_rsiHandle != INVALID_HANDLE)
   {
      IndicatorRelease(g_rsiHandle);
      g_rsiHandle = INVALID_HANDLE;
   }
   g_rsiTimeframeCache = -1;
   if(g_atrHandle != INVALID_HANDLE)
   {
      IndicatorRelease(g_atrHandle);
      g_atrHandle = INVALID_HANDLE;
   }
   g_atrPeriodCache = -1;
   for(int i = 0; i < BB_MT5_MA_CACHE_SIZE; i++)
   {
      if(g_maHandles[i] != INVALID_HANDLE)
      {
         IndicatorRelease(g_maHandles[i]);
         g_maHandles[i] = INVALID_HANDLE;
      }
      g_maPeriodsCache[i] = -1;
      g_maShiftsCache[i] = -1;
      g_maMethodsCache[i] = -1;
      g_maAppliedPriceCache[i] = -1;
   }
}

int _CompatBarsNeeded()
{
   int need = MathMax(InpDrawBandsBars, InpBackfillVisualBars);
   need = MathMax(need, 600);
   need += MathMax(80, InpTrendSlopeLookback + 20);
   return(MathMin(5000, need));
}

bool _RefreshSeriesData(int minBarsNeeded = 0)
{
   int requested = MathMax(_CompatBarsNeeded(), minBarsNeeded);
   int totalBars = Bars(_Symbol, _Period);
   if(totalBars <= 0)
   {
      g_Bars = 0;
      return(false);
   }

   int count = MathMin(totalBars, requested);
   MqlRates rates[];
   ArraySetAsSeries(rates, true);
   int copied = CopyRates(_Symbol, _Period, 0, count, rates);
   if(copied <= 0)
   {
      g_Bars = 0;
      return(false);
   }

   ArrayResize(g_Time, copied);
   ArrayResize(g_Open, copied);
   ArrayResize(g_High, copied);
   ArrayResize(g_Low, copied);
   ArrayResize(g_Close, copied);
   ArraySetAsSeries(g_Time, true);
   ArraySetAsSeries(g_Open, true);
   ArraySetAsSeries(g_High, true);
   ArraySetAsSeries(g_Low, true);
   ArraySetAsSeries(g_Close, true);

   for(int i = 0; i < copied; i++)
   {
      g_Time[i] = rates[i].time;
      g_Open[i] = rates[i].open;
      g_High[i] = rates[i].high;
      g_Low[i] = rates[i].low;
      g_Close[i] = rates[i].close;
   }

   g_Bars = copied;
   if(!SymbolInfoDouble(_Symbol, SYMBOL_POINT, g_Point))
      g_Point = _Point;
   return(true);
}

bool _ReadSingleBuffer(int handle, int bufferIndex, int shift, double &value)
{
   value = EMPTY_VALUE;
   if(handle == INVALID_HANDLE || shift < 0)
      return(false);
   double tmp[];
   ArraySetAsSeries(tmp, true);
   int copied = CopyBuffer(handle, bufferIndex, shift, 1, tmp);
   if(copied <= 0 || ArraySize(tmp) < 1)
      return(false);
   value = tmp[0];
   return(true);
}

bool _EnsureBandsHandle(int period, double deviation, int bandsShift, ENUM_APPLIED_PRICE appliedPrice)
{
   if(
      g_bandsHandle != INVALID_HANDLE
      && g_bandsPeriodCache == period
      && MathAbs(g_bandsDeviationCache - deviation) <= 0.0000001
      && g_bandsShiftCache == bandsShift
      && g_bandsAppliedPriceCache == (int)appliedPrice
   )
      return(true);

   if(g_bandsHandle != INVALID_HANDLE)
      IndicatorRelease(g_bandsHandle);

   g_bandsHandle = iBands(_Symbol, _Period, period, bandsShift, deviation, appliedPrice);
   if(g_bandsHandle == INVALID_HANDLE)
      return(false);

   g_bandsPeriodCache = period;
   g_bandsDeviationCache = deviation;
   g_bandsShiftCache = bandsShift;
   g_bandsAppliedPriceCache = (int)appliedPrice;
   return(true);
}

double _iBandsValue(string symbol, ENUM_TIMEFRAMES timeframe, int period, double deviation, int bandsShift, ENUM_APPLIED_PRICE appliedPrice, int mode, int shift)
{
   double value = EMPTY_VALUE;
   if(symbol != _Symbol || timeframe != _Period)
      return(value);
   if(!_EnsureBandsHandle(period, deviation, bandsShift, appliedPrice))
      return(value);
   if(!_ReadSingleBuffer(g_bandsHandle, mode, shift, value))
      return(EMPTY_VALUE);
   return(value);
}

bool _EnsureRsiHandle(ENUM_TIMEFRAMES timeframe, int period, ENUM_APPLIED_PRICE appliedPrice)
{
   if(
      g_rsiHandle != INVALID_HANDLE
      && g_rsiTimeframeCache == (int)timeframe
      && g_rsiPeriodCache == period
      && g_rsiAppliedPriceCache == (int)appliedPrice
   )
      return(true);
   if(g_rsiHandle != INVALID_HANDLE)
      IndicatorRelease(g_rsiHandle);
   g_rsiHandle = iRSI(_Symbol, timeframe, period, appliedPrice);
   if(g_rsiHandle == INVALID_HANDLE)
      return(false);
   g_rsiTimeframeCache = (int)timeframe;
   g_rsiPeriodCache = period;
   g_rsiAppliedPriceCache = (int)appliedPrice;
   return(true);
}

bool _EnsureAtrHandle(int period)
{
   if(g_atrHandle != INVALID_HANDLE && g_atrPeriodCache == period)
      return(true);

   if(g_atrHandle != INVALID_HANDLE)
      IndicatorRelease(g_atrHandle);

   g_atrHandle = iATR(_Symbol, _Period, period);
   if(g_atrHandle == INVALID_HANDLE)
      return(false);

   g_atrPeriodCache = period;
   return(true);
}

double _iRSIValue(string symbol, ENUM_TIMEFRAMES timeframe, int period, ENUM_APPLIED_PRICE appliedPrice, int shift)
{
   double value = EMPTY_VALUE;
   if(symbol != _Symbol)
      return(value);
   if(!_EnsureRsiHandle(timeframe, period, appliedPrice))
      return(value);
   if(!_ReadSingleBuffer(g_rsiHandle, 0, shift, value))
      return(EMPTY_VALUE);
   return(value);
}

double _iATRValue(string symbol, ENUM_TIMEFRAMES timeframe, int period, int shift)
{
   double value = EMPTY_VALUE;
   if(symbol != _Symbol || timeframe != _Period)
      return(value);
   if(!_EnsureAtrHandle(period))
      return(value);
   if(!_ReadSingleBuffer(g_atrHandle, 0, shift, value))
      return(EMPTY_VALUE);
   return(value);
}

int _AcquireMaHandle(int maPeriod, int maShift, int maMethod, int appliedPrice)
{
   for(int i = 0; i < BB_MT5_MA_CACHE_SIZE; i++)
   {
      if(
         g_maHandles[i] != INVALID_HANDLE
         && g_maPeriodsCache[i] == maPeriod
         && g_maShiftsCache[i] == maShift
         && g_maMethodsCache[i] == maMethod
         && g_maAppliedPriceCache[i] == appliedPrice
      )
         return(g_maHandles[i]);
   }

   int slot = -1;
   for(int j = 0; j < BB_MT5_MA_CACHE_SIZE; j++)
   {
      if(g_maHandles[j] == INVALID_HANDLE)
      {
         slot = j;
         break;
      }
   }
   if(slot < 0)
      slot = 0;

   if(g_maHandles[slot] != INVALID_HANDLE)
      IndicatorRelease(g_maHandles[slot]);

   int handle = iMA(_Symbol, _Period, maPeriod, maShift, (ENUM_MA_METHOD)maMethod, (ENUM_APPLIED_PRICE)appliedPrice);
   if(handle == INVALID_HANDLE)
      return(INVALID_HANDLE);

   g_maHandles[slot] = handle;
   g_maPeriodsCache[slot] = maPeriod;
   g_maShiftsCache[slot] = maShift;
   g_maMethodsCache[slot] = maMethod;
   g_maAppliedPriceCache[slot] = appliedPrice;
   return(handle);
}

double _iMAValue(string symbol, ENUM_TIMEFRAMES timeframe, int maPeriod, int maShift, int maMethod, int appliedPrice, int shift)
{
   double value = EMPTY_VALUE;
   if(symbol != _Symbol || timeframe != _Period)
      return(value);
   int handle = _AcquireMaHandle(maPeriod, maShift, maMethod, appliedPrice);
   if(handle == INVALID_HANDLE)
      return(value);
   if(!_ReadSingleBuffer(handle, 0, shift, value))
      return(EMPTY_VALUE);
   return(value);
}

double _SymbolAsk()
{
   double value = 0.0;
   if(!SymbolInfoDouble(_Symbol, SYMBOL_ASK, value))
      value = 0.0;
   return(value);
}

double _SymbolBid()
{
   double value = 0.0;
   if(!SymbolInfoDouble(_Symbol, SYMBOL_BID, value))
      value = 0.0;
   return(value);
}

double _ScalperPointValue()
{
   double pointValue = (g_Point > 0.0 ? g_Point : _Point);
   if(pointValue <= 0.0)
      return(_Point);

   long digitsLong = _Digits;
   SymbolInfoInteger(_Symbol, SYMBOL_DIGITS, digitsLong);
   int digitsLocal = (int)digitsLong;

   // Normaliza símbolos de 3/5 casas para o mesmo comportamento visual dos de 2/4 casas.
   if(digitsLocal == 3 || digitsLocal == 5)
      return(pointValue * 10.0);

   return(pointValue);
}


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
bool     g_invertSignalDirection = false;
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
string   g_scalperBacktestDateKeys[];
int      g_scalperBacktestDateWins[];
int      g_scalperBacktestDateLosses[];
int      g_scalperBacktestDateDraws[];
string   g_scalperBacktestYearKeys[];
int      g_scalperBacktestYearWins[];
int      g_scalperBacktestYearLosses[];
int      g_scalperBacktestYearDraws[];
int      g_scalperMgmtLevelCounts[];
datetime g_backtestFirstResultTs = 0;
datetime g_backtestLastResultTs = 0;
int      g_trendSlopeLookbackCurrent = 30;
ENUM_BB_FILTER_PRESET g_filterPresetCurrent = BB_FILTER_PRESET_M5;
int      g_rsiPeriodCurrent = 19;
double   g_rsiOversoldCurrent = 28.0;
double   g_rsiOverboughtCurrent = 72.0;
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
double   g_oppositeShadowMaxBodyRatioCurrent = 0.20;
bool     g_skipUntilLossEnabled = true;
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
bool     g_preCloseEnabled = false;
bool     g_enableNewsFilter = true;
bool     g_enableSignalCooldown = true;
bool     g_nextCandleColorConfirmEnabled = true;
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
int      g_scalperScoreWins = 0;
int      g_scalperScoreLosses = 0;
int      g_scalperScoreDraws = 0;
int      g_scalperScoreSignals = 0;
int      g_scalperCurrentLossStreak = 0;
int      g_scalperMaxLossStreak = 0;
int      g_scalperMgmtLevel = 1;
int      g_scalperMgmtHand = 1;
bool     g_scalperMgmtCycleHadLoss = false;
double   g_scalperMgmtLossSumMoney = 0.0;
double   g_scalperMgmtNextRiskMoney = 0.0;
double   g_scalperMgmtNextLots = 0.0;
int      g_scalperMgmtHighestLevelReached = 0;
double   g_scalperMgmtHighestLotsReached = 0.0;
bool     g_scalperMgmtPendingEntry = false;
double   g_scalperMgmtPendingStakeMoney = 0.0;
double   g_scalperMgmtPendingProfitMoney = 0.0;
double   g_scalperMgmtPendingLots = 0.0;
int      g_scalperMgmtPendingLevel = 1;
int      g_scalperMgmtPendingHand = 1;
ulong    g_scalperTpPositionIds[];
ulong    g_scalperMgmtPositionIds[];
double   g_scalperMgmtPositionStakeMoney[];
double   g_scalperMgmtPositionProfitMoney[];
double   g_scalperMgmtPositionLots[];
int      g_scalperMgmtPositionLevels[];
int      g_scalperMgmtPositionHands[];
double   g_scalperMgmtLevelSessionPnL[];
bool     g_newsFilterUnavailableWarned = false;
ulong    g_lastSeriesRefreshMs = 0;
datetime g_lastSeriesBarTime = 0;
ulong    g_lastUiRefreshMs = 0;
ulong    g_lastScoreHeartbeatMs = 0;
datetime g_lastBandsRefreshBarTime = 0;
bool     g_globalScoreCacheReady = false;
int      g_globalScoreCacheRevision = 0;
ulong    g_globalScoreCacheUpdatedAtMs = 0;
int      g_cachedGlobalWins = 0;
int      g_cachedGlobalLosses = 0;
int      g_cachedGlobalDraws = 0;
int      g_cachedGlobalSignals = 0;
int      g_cachedPatternWins[BB_PATTERN_SCORE_COUNT];
int      g_cachedPatternLosses[BB_PATTERN_SCORE_COUNT];
int      g_cachedPatternDraws[BB_PATTERN_SCORE_COUNT];
int      g_cachedPatternSignals[BB_PATTERN_SCORE_COUNT];
ulong    g_lastUiClickMs = 0;
bool     g_pendingDeferredScoreRefresh = false;
bool     g_pendingDeferredConfigRefresh = false;

bool _UseSharedUiState()
{
   return(MQLInfoInteger(MQL_TESTER) == 0);
}

ulong _NowMs()
{
   return((ulong)GetTickCount());
}

void _InvalidateGlobalScoreCache()
{
   g_globalScoreCacheReady = false;
   g_globalScoreCacheRevision = 0;
   g_globalScoreCacheUpdatedAtMs = 0;
}

bool _LoadAllSharedUiState()
{
   bool changed = false;
   if(!_UseSharedUiState())
      return(false);

   changed = _LoadSharedSignalMode();
   if(_LoadSharedInvertSignalDirection()) changed = true;
   if(_LoadSharedTrendFilterEnabled()) changed = true;
   if(_LoadSharedTrendLookback()) changed = true;
   if(_LoadSharedRsiPresetSettings()) changed = true;
   if(_LoadSharedBandPresetSettings()) changed = true;
   if(_LoadSharedHammerShadowSettings()) changed = true;
   if(_LoadSharedFilterPreset()) changed = true;
   if(_LoadSharedPatternToggles()) changed = true;
   if(_LoadSharedSkipUntilLossEnabled()) changed = true;
   if(_LoadSharedPreCloseEnabled()) changed = true;
   if(_LoadSharedNewsFilterEnabled()) changed = true;
   if(_LoadSharedSignalCooldownEnabled()) changed = true;
   if(_LoadSharedNextCandleColorConfirmEnabled()) changed = true;
   return(changed);
}

bool _RefreshSeriesDataIfNeeded(bool force = false, int minBarsNeeded = 0)
{
   datetime barTime = iTime(_Symbol, _Period, 0);
   ulong nowMs = _NowMs();
   if(!force &&
      g_Bars > 0 &&
      barTime > 0 &&
      barTime == g_lastSeriesBarTime &&
      (nowMs - g_lastSeriesRefreshMs) < BB_SERIES_REFRESH_MS)
      return(true);

   bool ok = _RefreshSeriesData(minBarsNeeded);
   if(ok)
   {
      g_lastSeriesRefreshMs = nowMs;
      if(g_Bars > 0)
         g_lastSeriesBarTime = Time[0];
   }
   return(ok);
}

bool _ShouldRefreshUiByInterval()
{
   return((_NowMs() - g_lastUiRefreshMs) >= BB_UI_REFRESH_MS);
}

bool _ShouldSyncGlobalScoreHeartbeat()
{
   return((_NowMs() - g_lastScoreHeartbeatMs) >= BB_SCORE_HEARTBEAT_MS);
}

bool _UiClickGuardActive()
{
   return(g_lastUiClickMs > 0 && (_NowMs() - g_lastUiClickMs) < BB_UI_CLICK_GUARD_MS);
}

void _MarkUiInteraction()
{
   g_lastUiClickMs = _NowMs();
}

void _UpdateGlobalScoreCache(bool force = false)
{
   int currentRevision = _CurrentGlobalScoreRevision();
   ulong nowMs = _NowMs();
   if(!force &&
      g_globalScoreCacheReady &&
      g_globalScoreCacheRevision == currentRevision &&
      (nowMs - g_globalScoreCacheUpdatedAtMs) < BB_GLOBAL_SCORE_CACHE_MS)
      return;

   g_cachedGlobalWins = 0;
   g_cachedGlobalLosses = 0;
   g_cachedGlobalDraws = 0;
   g_cachedGlobalSignals = 0;
   ArrayInitialize(g_cachedPatternWins, 0);
   ArrayInitialize(g_cachedPatternLosses, 0);
   ArrayInitialize(g_cachedPatternDraws, 0);
   ArrayInitialize(g_cachedPatternSignals, 0);

   int total = GlobalVariablesTotal();
   datetime nowTs = TimeCurrent();
   double nowFallback = (double)GetTickCount();
   for(int i = 0; i < total; i++)
   {
      string gvName = GlobalVariableName(i);
      if(StringFind(gvName, "BB_SCORE_") != 0) continue;
      if(StringFind(gvName, "_ACTIVE") < 0) continue;

      double activeAt = GlobalVariableGet(gvName);
      if((nowTs > 0 && activeAt > 0.0 && (double)nowTs - activeAt > 180.0) ||
         (nowTs <= 0 && nowFallback - activeAt > 180000.0))
         continue;

      string prefix = StringSubstr(gvName, 0, StringLen(gvName) - StringLen("_ACTIVE"));
      if((int)MathRound(GlobalVariableGet(prefix + "_REV")) != currentRevision)
         continue;

      g_cachedGlobalWins += (int)GlobalVariableGet(prefix + "_W");
      g_cachedGlobalLosses += (int)GlobalVariableGet(prefix + "_L");
      g_cachedGlobalDraws += (int)GlobalVariableGet(prefix + "_D");
      g_cachedGlobalSignals += (int)GlobalVariableGet(prefix + "_S");
      for(int p = 0; p < BB_PATTERN_SCORE_COUNT; p++)
      {
         g_cachedPatternWins[p] += (int)GlobalVariableGet(prefix + "_PW_" + IntegerToString(p));
         g_cachedPatternLosses[p] += (int)GlobalVariableGet(prefix + "_PL_" + IntegerToString(p));
         g_cachedPatternDraws[p] += (int)GlobalVariableGet(prefix + "_PD_" + IntegerToString(p));
         g_cachedPatternSignals[p] += (int)GlobalVariableGet(prefix + "_PS_" + IntegerToString(p));
      }
   }

   g_globalScoreCacheReady = true;
   g_globalScoreCacheRevision = currentRevision;
   g_globalScoreCacheUpdatedAtMs = nowMs;
}

void _ProcessScoreRefreshEvent()
{
   _InvalidateGlobalScoreCache();
   _SyncGlobalScoreboard();
   _RefreshChartUi();
}

void _ProcessConfigRefreshEvent()
{
   bool changed = _LoadAllSharedUiState();
   if(changed)
      _RebuildSignalVisuals();
   else
   {
      _InvalidateGlobalScoreCache();
      _SyncGlobalScoreboard();
      _RefreshChartUi();
   }
}

bool _UseMasterUiMode()
{
   return(InpEnableMasterUiMode);
}

string _SharedMasterUiChartKey()
{
   return("BB_CFG_MASTER_UI_CHART_MT5");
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
   if(!_UseSharedUiState())
      return(InpThisChartIsMasterUi ? ChartID() : 0);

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
   if(!_UseMasterUiMode() || !_UseSharedUiState())
      return;

   string key = _SharedMasterUiChartKey();
   if(InpThisChartIsMasterUi)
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

   // If this chart is explicitly marked as master, honor it immediately.
   if(InpThisChartIsMasterUi)
      return(true);

   long masterChartId = _CurrentMasterUiChartId();
   if(masterChartId <= 0)
      return(false);
   return(masterChartId == ChartID());
}

bool _ShouldShowFullChartUi()
{
   return(InpEnableChartUi && _ThisChartIsMasterUi());
}

bool _ShouldShowLocalOnlyScoreUi()
{
   return(InpEnableScorePanel && _UseMasterUiMode() && !_ThisChartIsMasterUi());
}

bool _SymbolUsesNewsCurrency(string currencyCode)
{
   string code = _ToUpper(_Trim(currencyCode));
   if(code == "")
      return(false);

   string baseCurrency = _ToUpper(SymbolInfoString(_Symbol, SYMBOL_CURRENCY_BASE));
   string profitCurrency = _ToUpper(SymbolInfoString(_Symbol, SYMBOL_CURRENCY_PROFIT));
   string marginCurrency = _ToUpper(SymbolInfoString(_Symbol, SYMBOL_CURRENCY_MARGIN));
   if(baseCurrency == code || profitCurrency == code || marginCurrency == code)
      return(true);

   return(StringFind(_ToUpper(_Symbol), code) >= 0);
}

bool _FindBlockingNewsEvent(datetime signalTs,
                            MqlCalendarValue &matchValue,
                            MqlCalendarEvent &matchEvent,
                            string &matchCurrency)
{
   matchCurrency = "";
   if(!g_enableNewsFilter)
      return(false);
   if(MQLInfoInteger(MQL_TESTER) != 0)
   {
      if(InpEnableLog && !g_newsFilterUnavailableWarned)
      {
         Print("Filtro de noticias: calendario economico do MT5 nao esta disponivel no tester. Filtro ignorado.");
         g_newsFilterUnavailableWarned = true;
      }
      return(false);
   }

   int beforeMinutes = MathMax(0, InpNewsBlockBeforeMinutes);
   int afterMinutes = MathMax(0, InpNewsBlockAfterMinutes);
   datetime windowFrom = signalTs - (beforeMinutes * 60);
   datetime windowTo = signalTs + (afterMinutes * 60);
   string currencies[2] = {"EUR", "USD"};
   long bestDistance = LONG_MAX;
   bool found = false;

   for(int c = 0; c < 2; c++)
   {
      string currency = currencies[c];
      if(!_SymbolUsesNewsCurrency(currency))
         continue;

      MqlCalendarValue values[];
      ResetLastError();
      int count = CalendarValueHistory(values, windowFrom, windowTo, NULL, currency);
      if(count < 0)
      {
         if(InpEnableLog && !g_newsFilterUnavailableWarned)
         {
            Print("Filtro de noticias: falha ao consultar calendario do MT5. erro=", GetLastError());
            g_newsFilterUnavailableWarned = true;
         }
         continue;
      }

      for(int i = 0; i < count; i++)
      {
         if(values[i].time <= 0)
            continue;

         MqlCalendarEvent eventInfo;
         if(!CalendarEventById(values[i].event_id, eventInfo))
            continue;
         if(eventInfo.importance != CALENDAR_IMPORTANCE_HIGH)
            continue;

         long distance = (long)MathAbs((double)(values[i].time - signalTs));
         if(!found || distance < bestDistance)
         {
            found = true;
            bestDistance = distance;
            matchValue = values[i];
            matchEvent = eventInfo;
            matchCurrency = currency;
         }
      }
   }

   return(found);
}

string _NewsBlockReasonText(string currency, MqlCalendarValue &valueInfo, MqlCalendarEvent &eventInfo, datetime signalTs)
{
   int diffMinutes = (int)MathRound((double)(valueInfo.time - signalTs) / 60.0);
   string whenText = "agora";
   if(diffMinutes > 0)
      whenText = StringFormat("em %d min", diffMinutes);
   else if(diffMinutes < 0)
      whenText = StringFormat("ha %d min", MathAbs(diffMinutes));

   string eventName = eventInfo.name;
   if(eventName == "")
      eventName = "evento sem nome";

   return(StringFormat("%s 3 estrelas: %s (%s)",
                       _ToUpper(currency),
                       eventName,
                       whenText));
}

double _SignalAnchorPrice(string direction, datetime signalBarTime)
{
   string dir = _ResolveOperationalDirection(direction);
   if(signalBarTime <= 0 || dir == "unknown")
      return(0.0);

   for(int shift = 0; shift < g_Bars; shift++)
   {
      if(Time[shift] != signalBarTime)
         continue;
      return(dir == "call" ? Low[shift] : High[shift]);
   }
   return(0.0);
}

datetime _HistoricalSignalTimestamp(int signalShift)
{
   if(signalShift < 1 || signalShift >= g_Bars)
      return(0);
   int nextShift = signalShift - 1;
   if(nextShift < 0 || nextShift >= g_Bars)
      return(Time[signalShift]);
   return(Time[nextShift]);
}

void _DrawNewsBlockedLabel(string direction, datetime barTime, double anchorPrice, string shortText, string reasonText)
{
   if(barTime <= 0 || anchorPrice <= 0.0)
      return;

   string dir = _ResolveOperationalDirection(direction);
   string labelName = "BB_NEWS_" + IntegerToString((int)barTime) + "_" + dir;
   if(ObjectFind(0, labelName) < 0)
      ObjectCreate(0, labelName, OBJ_TEXT, 0, barTime, anchorPrice);

   double offset = MathMax(8, InpPatternLabelOffsetPoints + 12) * g_Point;
   double price = (dir == "call" ? anchorPrice - offset : anchorPrice + offset);
   ObjectMove(0, labelName, 0, barTime, price);
   ObjectSetString(0, labelName, OBJPROP_TEXT, shortText);
   ObjectSetString(0, labelName, OBJPROP_FONT, "Arial");
   ObjectSetInteger(0, labelName, OBJPROP_FONTSIZE, 8);
   ObjectSetInteger(0, labelName, OBJPROP_COLOR, clrRed);
   ObjectSetInteger(0, labelName, OBJPROP_ANCHOR, (dir == "call" ? ANCHOR_RIGHT_LOWER : ANCHOR_RIGHT_UPPER));
   ObjectSetInteger(0, labelName, OBJPROP_BACK, false);
   ObjectSetInteger(0, labelName, OBJPROP_HIDDEN, false);
   ObjectSetInteger(0, labelName, OBJPROP_SELECTABLE, false);
   ObjectSetInteger(0, labelName, OBJPROP_SELECTED, false);
   if(reasonText != "")
      ObjectSetString(0, labelName, OBJPROP_TOOLTIP, reasonText);
}

bool _DrawNewsBlockedSignal(string direction, string pattern, datetime signalBarTime, string reasonText)
{
   double anchorPrice = _SignalAnchorPrice(direction, signalBarTime);
   if(anchorPrice <= 0.0)
      return(false);

   string shortText = "Bloq. noticia";
   if(_ToLower(_Trim(pattern)) == "rsi")
      shortText = "Bloq. noticia RSI";
   _DrawNewsBlockedLabel(direction, signalBarTime, anchorPrice, shortText, reasonText);
   return(true);
}

bool _BlockSignalByNewsIfNeeded(string direction, string pattern, datetime signalBarTime)
{
   MqlCalendarValue newsValue;
   MqlCalendarEvent newsEvent;
   string newsCurrency = "";
   datetime signalTs = TimeCurrent();
   if(!_FindBlockingNewsEvent(signalTs, newsValue, newsEvent, newsCurrency))
      return(false);

   g_lastTriggeredSignalBarTime = signalBarTime;
   if(InpEnableLog)
   {
      Print("Filtro de noticias: sinal bloqueado. sym=", _Symbol,
            " dir=", _NormalizeDirection(direction),
            " pattern=", pattern,
            " motivo=", _NewsBlockReasonText(newsCurrency, newsValue, newsEvent, signalTs));
   }
   _DrawNewsBlockedSignal(direction, pattern, signalBarTime, _NewsBlockReasonText(newsCurrency, newsValue, newsEvent, signalTs));
   return(true);
}

bool _WouldBlockSignalByNewsAt(datetime signalTs,
                               string direction,
                               string pattern,
                               datetime signalBarTime,
                               bool drawMarker)
{
   MqlCalendarValue newsValue;
   MqlCalendarEvent newsEvent;
   string newsCurrency = "";
   if(!_FindBlockingNewsEvent(signalTs, newsValue, newsEvent, newsCurrency))
      return(false);

   if(drawMarker)
      _DrawNewsBlockedSignal(direction, pattern, signalBarTime, _NewsBlockReasonText(newsCurrency, newsValue, newsEvent, signalTs));
   return(true);
}

int OnInit()
{
   _InitCompatCaches();
   _RefreshSeriesDataIfNeeded(true);
   _EnsureMasterUiChartRegistration();
   _CurrentGlobalScoreRevision();
   g_signalModeCurrent = InpSignalMode;
   g_invertSignalDirection = InpInvertSignalDirection;
   _LoadPatternTogglesFromInputs();
   g_useEmaTrendFilter = InpUseEmaTrendFilter;
   g_trendSlopeLookbackCurrent = MathMax(1, InpTrendSlopeLookback);
   g_skipUntilLossEnabled = InpEnableSkipUntilLossCycle;
   // Com confirmacao da proxima vela, entrada antecipada fica OFF por padrao.
   g_preCloseEnabled = !InpConfirmNextCandleColor;
   g_enableNewsFilter = InpEnableNewsFilter;
   g_enableSignalCooldown = InpEnableSignalCooldown;
   g_nextCandleColorConfirmEnabled = InpConfirmNextCandleColor;
   _ResetScalperMgmtCycle();
   _ClearScalperMgmtPendingEntry();
   g_rsiPeriodM15Current = MathMax(2, InpRsiPeriod);
   g_rsiOversoldM15Current = InpRsiOversold;
   g_rsiOverboughtM15Current = InpRsiOverbought;
   g_rsiPeriodM5Current = MathMax(2, InpRsiPeriod);
   g_rsiOversoldM5Current = InpRsiOversold;
   g_rsiOverboughtM5Current = InpRsiOverbought;
   g_bandNearToleranceM15Current = MathMax(0, InpBandNearTolerancePoints);
   g_bandMinPenetrationM15Current = MathMax(0, InpBandMinPenetrationPoints);
   g_bandNearToleranceM5Current = MathMax(0, InpBandNearTolerancePoints);
   g_bandMinPenetrationM5Current = MathMax(0, InpBandMinPenetrationPoints);
   g_oppositeShadowMaxBodyRatioCurrent = _ClampHammerOppositeShadowRatio(InpOppositeShadowMaxBodyRatio);
   _ApplyFilterPreset(InpFilterPreset);
   if(_UseSharedUiState())
   {
      _LoadSharedSignalMode();
      _LoadSharedInvertSignalDirection();
      _LoadSharedTrendFilterEnabled();
      _LoadSharedTrendLookback();
      _LoadSharedRsiPresetSettings();
      _LoadSharedBandPresetSettings();
      _LoadSharedHammerShadowSettings();
      _LoadSharedFilterPreset();
      _LoadSharedPatternToggles();
      _LoadSharedSkipUntilLossEnabled();
      _LoadSharedPreCloseEnabled();
      _LoadSharedNewsFilterEnabled();
      _LoadSharedSignalCooldownEnabled();
      _LoadSharedNextCandleColorConfirmEnabled();
   }
   if(InpEnableLog)
      Print("EA Bollinger Candles Bridge iniciado. fonte=", _ResolveSignalFonte(""), " tf=", _GetTimeframeString());
   if(InpEnableLog && g_enableNewsFilter && MQLInfoInteger(MQL_TESTER) != 0)
      Print("Filtro de noticias ativo, mas o calendario economico do MT5 nao funciona no tester.");
   _DeleteObjectsByPrefix("BB_SIG_");
   _DeleteObjectsByPrefix("BB_PAT_");
   _DeleteObjectsByPrefix("BB_TOUCH_");
   _DeleteObjectsByPrefix("BB_NEWS_");
   if(g_Bars > 2)
      g_lastClosedBarTime = Time[1];
   _UpdateBollingerVisuals();
   g_lastBandsRefreshBarTime = g_lastClosedBarTime;
   _CreateChartUi();
   if(InpBackfillVisualsOnInit)
      _BackfillHistoricalVisuals();
   _SyncGlobalScoreboard();
   EventSetTimer(1);
   return(INIT_SUCCEEDED);
}

void OnDeinit(const int reason)
{
   EventKillTimer();
   _ClearGalePending();
   _RebuildScalperScoresFromHistory();
   _WriteBacktestReportTxt();
   if(_UseMasterUiMode() && _UseSharedUiState() && _CurrentMasterUiChartId() == ChartID())
      GlobalVariableDel(_SharedMasterUiChartKey());
   _ReleaseCompatHandles();
   _DeleteBollingerVisuals();
   _DeleteObjectsByPrefix("BB_SIG_");
   _DeleteObjectsByPrefix("BB_PAT_");
   _DeleteObjectsByPrefix("BB_TOUCH_");
   _DeleteObjectsByPrefix("BB_NEWS_");
   _DeleteChartUi();
   _DeleteGlobalScoreboard();
}

void OnTick()
{
   if(!_RefreshSeriesDataIfNeeded(false)) return;
   if(g_Bars < MathMax(10, InpBollingerPeriod + 5)) return;
   _ManageScalperRunnerPositions();
   _ProcessPendingVirtualResult();
   _ProcessPendingGaleVirtualResult();
   _ProcessSkipCyclePending();
   _TryPreCloseSignal();

   datetime closedBarTime = iTime(_Symbol, _Period, 1);
   if(closedBarTime <= 0 || closedBarTime == g_lastClosedBarTime) return;
   g_lastClosedBarTime = closedBarTime;
   _UpdateBollingerVisuals();
   g_lastBandsRefreshBarTime = closedBarTime;
   _OnNewClosedBar();
}

void OnTimer()
{
   _RefreshSeriesDataIfNeeded(false);
   _EnsureMasterUiChartRegistration();

   if(!_UiClickGuardActive())
   {
      if(g_pendingDeferredConfigRefresh)
      {
         g_pendingDeferredConfigRefresh = false;
         g_pendingDeferredScoreRefresh = false;
         _ProcessConfigRefreshEvent();
         return;
      }
      if(g_pendingDeferredScoreRefresh)
      {
         g_pendingDeferredScoreRefresh = false;
         _ProcessScoreRefreshEvent();
         return;
      }
   }

   if(g_Bars >= MathMax(10, InpBollingerPeriod + 5))
   {
      if(_LoadAllSharedUiState())
      {
         _RebuildSignalVisuals();
         return;
      }

      datetime closedBarTime = iTime(_Symbol, _Period, 1);
      if(closedBarTime > 0 && closedBarTime != g_lastBandsRefreshBarTime)
      {
         _UpdateBollingerVisuals();
         g_lastBandsRefreshBarTime = closedBarTime;
      }
   }

   if(_ShouldSyncGlobalScoreHeartbeat())
      _SyncGlobalScoreboard();
   if(_ShouldRefreshUiByInterval() && !_UiClickGuardActive())
      _RefreshChartUi();
}

void OnChartEvent(const int id, const long &lparam, const double &dparam, const string &sparam)
{
   if(id == CHARTEVENT_CUSTOM + BB_EVENT_FORCE_SCORE_REFRESH && sparam == "BB_FORCE_SCORE_REFRESH")
   {
      if(_UiClickGuardActive())
      {
         g_pendingDeferredScoreRefresh = true;
         return;
      }
      _ProcessScoreRefreshEvent();
      return;
   }

   if(id == CHARTEVENT_CUSTOM + BB_EVENT_FORCE_CONFIG_REFRESH && sparam == "BB_FORCE_CONFIG_REFRESH")
   {
      if(_UiClickGuardActive())
      {
         g_pendingDeferredConfigRefresh = true;
         return;
      }
      _ProcessConfigRefreshEvent();
      return;
   }

   if(!InpEnableChartUi) return;
   if(id != CHARTEVENT_OBJECT_CLICK) return;
   if(StringFind(sparam, "BB_UI_") == 0)
      _MarkUiInteraction();

   if(sparam == "BB_UI_MODE_TOUCH_RSI")
   {
      _SetSignalMode(BB_SIGNAL_TOUCH_RSI, true);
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

   if(sparam == "BB_UI_INVERT_SIGNAL_TOGGLE")
   {
      _ToggleInvertSignalDirection();
      return;
   }

   if(sparam == "BB_UI_TREND_TOGGLE")
   {
      _ToggleTrendFilter();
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

   if(sparam == "BB_UI_FILTER_PRESET")
   {
      _ToggleFilterPreset();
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

   if(sparam == "BB_UI_HAMMER_WICK_DEC")
   {
      _AdjustHammerOppositeShadowRatio(-0.05);
      return;
   }

   if(sparam == "BB_UI_HAMMER_WICK_INC")
   {
      _AdjustHammerOppositeShadowRatio(0.05);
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

   if(sparam == "BB_UI_NEWS_FILTER_TOGGLE")
   {
      _ToggleNewsFilter();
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

   if(_HandlePatternToggleClick(sparam))
      return;
}

int _VisualHistoryBars()
{
   return(MathMax(10, MathMax(InpDrawBandsBars, InpBackfillVisualBars)));
}

void _UpdateBollingerVisuals()
{
   if(!InpDrawBollingerBands)
   {
      _DeleteBollingerVisuals();
      return;
   }

   int barsToDraw = _VisualHistoryBars();
   int maxShift = MathMin(g_Bars - 1, barsToDraw);
   if(maxShift < 2) return;

   if(!_EnsureBandsHandle(InpBollingerPeriod, InpBollingerDeviation, InpBollingerShift, InpBollingerAppliedPrice))
      return;

   int copyCount = maxShift + 2;
   double upper[];
   double middle[];
   double lower[];
   ArraySetAsSeries(upper, true);
   ArraySetAsSeries(middle, true);
   ArraySetAsSeries(lower, true);
   if(CopyBuffer(g_bandsHandle, BB_BANDS_MODE_UPPER, 0, copyCount, upper) <= maxShift) return;
   if(CopyBuffer(g_bandsHandle, BB_BANDS_MODE_MAIN, 0, copyCount, middle) <= maxShift) return;
   if(CopyBuffer(g_bandsHandle, BB_BANDS_MODE_LOWER, 0, copyCount, lower) <= maxShift) return;

   for(int shift = 1; shift <= maxShift; shift++)
   {
      datetime t1 = Time[shift + 1];
      datetime t2 = Time[shift];
      double upper1 = upper[shift + 1];
      double upper2 = upper[shift];
      double middle1 = middle[shift + 1];
      double middle2 = middle[shift];
      double lower1 = lower[shift + 1];
      double lower2 = lower[shift];

      _UpsertBandSegment("BB_UPPER_", shift, t1, upper1, t2, upper2, InpUpperBandColor);
      _UpsertBandSegment("BB_MIDDLE_", shift, t1, middle1, t2, middle2, InpMiddleBandColor);
      _UpsertBandSegment("BB_LOWER_", shift, t1, lower1, t2, lower2, InpLowerBandColor);
   }

   _DeleteUnusedBandSegments("BB_UPPER_", maxShift);
   _DeleteUnusedBandSegments("BB_MIDDLE_", maxShift);
   _DeleteUnusedBandSegments("BB_LOWER_", maxShift);
}

void _UpsertBandSegment(string prefix, int index, datetime t1, double p1, datetime t2, double p2, color lineColor)
{
   if(t1 <= 0 || t2 <= 0 || p1 <= 0.0 || p2 <= 0.0) return;
   string segmentName = prefix + IntegerToString(index);
   if(ObjectFind(0, segmentName) < 0)
      ObjectCreate(0, segmentName, OBJ_TREND, 0, t1, p1, t2, p2);
   else
   {
      ObjectMove(0, segmentName, 0, t1, p1);
      ObjectMove(0, segmentName, 1, t2, p2);
   }
   ObjectSetInteger(0, segmentName, OBJPROP_RAY_LEFT, false);
   ObjectSetInteger(0, segmentName, OBJPROP_RAY_RIGHT, false);
   ObjectSetInteger(0, segmentName, OBJPROP_COLOR, lineColor);
   ObjectSetInteger(0, segmentName, OBJPROP_WIDTH, InpBandLineWidth);
   ObjectSetInteger(0, segmentName, OBJPROP_STYLE, STYLE_SOLID);
   ObjectSetInteger(0, segmentName, OBJPROP_BACK, false);
   ObjectSetInteger(0, segmentName, OBJPROP_HIDDEN, true);
   ObjectSetInteger(0, segmentName, OBJPROP_SELECTABLE, false);
   ObjectSetInteger(0, segmentName, OBJPROP_SELECTED, false);
}

void _DeleteUnusedBandSegments(string prefix, int usedMaxShift)
{
   int start = MathMax(1, usedMaxShift + 1);
   int stop = MathMax(start + 50, MathMax(_VisualHistoryBars(), g_Bars) + 50);
   for(int i = start; i <= stop; i++)
   {
      string segmentName = prefix + IntegerToString(i);
      if(ObjectFind(0, segmentName) >= 0)
         ObjectDelete(0, segmentName);
   }
}

void _DeleteBollingerVisuals()
{
   _DeleteUnusedBandSegments("BB_UPPER_", 1);
   _DeleteUnusedBandSegments("BB_MIDDLE_", 1);
   _DeleteUnusedBandSegments("BB_LOWER_", 1);
   ChartRedraw(0);
}

color _GrayColor(int shade)
{
   int v = shade;
   if(v < 0) v = 0;
   if(v > 255) v = 255;
   return((color)((v << 16) | (v << 8) | v));
}

void _CreateUiLabel(string objName, string text, int x, int y, color c, int fontSize)
{
   if(ObjectFind(0, objName) < 0)
      ObjectCreate(0, objName, OBJ_LABEL, 0, 0, 0);
   ObjectSetInteger(0, objName, OBJPROP_CORNER, InpUiCorner);
   ObjectSetInteger(0, objName, OBJPROP_XDISTANCE, x);
   ObjectSetInteger(0, objName, OBJPROP_YDISTANCE, y);
   ObjectSetString(0, objName, OBJPROP_TEXT, text);
   ObjectSetInteger(0, objName, OBJPROP_COLOR, c);
   ObjectSetInteger(0, objName, OBJPROP_FONTSIZE, fontSize);
   ObjectSetInteger(0, objName, OBJPROP_HIDDEN, false);
   ObjectSetInteger(0, objName, OBJPROP_SELECTABLE, false);
}

void _CreateUiLabelCorner(string objName, string text, int x, int y, int corner, color c, int fontSize)
{
   if(ObjectFind(0, objName) < 0)
      ObjectCreate(0, objName, OBJ_LABEL, 0, 0, 0);
   ObjectSetInteger(0, objName, OBJPROP_CORNER, corner);
   ObjectSetInteger(0, objName, OBJPROP_XDISTANCE, x);
   ObjectSetInteger(0, objName, OBJPROP_YDISTANCE, y);
   ObjectSetString(0, objName, OBJPROP_TEXT, text);
   ObjectSetString(0, objName, OBJPROP_FONT, "Arial");
   ObjectSetInteger(0, objName, OBJPROP_FONTSIZE, fontSize);
   ObjectSetInteger(0, objName, OBJPROP_COLOR, c);
   ObjectSetInteger(0, objName, OBJPROP_HIDDEN, false);
   ObjectSetInteger(0, objName, OBJPROP_SELECTABLE, false);
}

void _CreateUiBoxCorner(string objName, int x, int y, int w, int h, int corner, color bg, color border)
{
   if(ObjectFind(0, objName) < 0)
      ObjectCreate(0, objName, OBJ_RECTANGLE_LABEL, 0, 0, 0);
   ObjectSetInteger(0, objName, OBJPROP_CORNER, corner);
   ObjectSetInteger(0, objName, OBJPROP_XDISTANCE, x);
   ObjectSetInteger(0, objName, OBJPROP_YDISTANCE, y);
   ObjectSetInteger(0, objName, OBJPROP_XSIZE, w);
   ObjectSetInteger(0, objName, OBJPROP_YSIZE, h);
   ObjectSetInteger(0, objName, OBJPROP_BGCOLOR, bg);
   ObjectSetInteger(0, objName, OBJPROP_BORDER_COLOR, border);
   ObjectSetInteger(0, objName, OBJPROP_COLOR, border);
   ObjectSetInteger(0, objName, OBJPROP_STYLE, STYLE_SOLID);
   ObjectSetInteger(0, objName, OBJPROP_WIDTH, 1);
   ObjectSetInteger(0, objName, OBJPROP_BACK, false);
   ObjectSetInteger(0, objName, OBJPROP_HIDDEN, false);
   ObjectSetInteger(0, objName, OBJPROP_SELECTABLE, false);
   ObjectSetInteger(0, objName, OBJPROP_ZORDER, 0);
}

void _CreateUiButton(string objName, string text, int x, int y, int w, int h, color bg, color fg)
{
   if(ObjectFind(0, objName) < 0)
      ObjectCreate(0, objName, OBJ_BUTTON, 0, 0, 0);
   ObjectSetInteger(0, objName, OBJPROP_CORNER, InpUiCorner);
   ObjectSetInteger(0, objName, OBJPROP_XDISTANCE, x);
   ObjectSetInteger(0, objName, OBJPROP_YDISTANCE, y);
   ObjectSetInteger(0, objName, OBJPROP_XSIZE, w);
   ObjectSetInteger(0, objName, OBJPROP_YSIZE, h);
   ObjectSetString(0, objName, OBJPROP_TEXT, text);
   ObjectSetInteger(0, objName, OBJPROP_BGCOLOR, bg);
   ObjectSetInteger(0, objName, OBJPROP_COLOR, fg);
   ObjectSetInteger(0, objName, OBJPROP_BORDER_COLOR, clrDimGray);
   ObjectSetInteger(0, objName, OBJPROP_HIDDEN, false);
   ObjectSetInteger(0, objName, OBJPROP_SELECTABLE, false);
   ObjectSetInteger(0, objName, OBJPROP_SELECTED, false);
   ObjectSetInteger(0, objName, OBJPROP_ZORDER, 100);
}

void _CreateUiBox(string objName, int x, int y, int w, int h, color bg, color border)
{
   if(ObjectFind(0, objName) < 0)
      ObjectCreate(0, objName, OBJ_RECTANGLE_LABEL, 0, 0, 0);
   ObjectSetInteger(0, objName, OBJPROP_CORNER, InpUiCorner);
   ObjectSetInteger(0, objName, OBJPROP_XDISTANCE, x);
   ObjectSetInteger(0, objName, OBJPROP_YDISTANCE, y);
   ObjectSetInteger(0, objName, OBJPROP_XSIZE, w);
   ObjectSetInteger(0, objName, OBJPROP_YSIZE, h);
   ObjectSetInteger(0, objName, OBJPROP_BGCOLOR, bg);
   ObjectSetInteger(0, objName, OBJPROP_BORDER_COLOR, border);
   ObjectSetInteger(0, objName, OBJPROP_HIDDEN, false);
   ObjectSetInteger(0, objName, OBJPROP_SELECTABLE, false);
   ObjectSetInteger(0, objName, OBJPROP_SELECTED, false);
   ObjectSetInteger(0, objName, OBJPROP_ZORDER, 0);
}

void _RenderLocalScoreUi(int x, int scoreY)
{
   int panelW = MathMax(InpUiButtonW + 55, 210);
   int panelH = 50;
   _CreateUiBox("BB_UI_SCORE_LOCAL_BOX", x - 4, scoreY - 2, panelW, panelH, _GrayColor(20), clrDimGray);
   _CreateUiLabel("BB_UI_SCORE_LOCAL_TITLE", "Placar do ativo", x + 4, scoreY + 2, clrWhite, 9);
   _CreateUiLabel("BB_UI_SCORE_LOCAL_L1", _ScoreLine1(g_scoreWins, g_scoreLosses), x + 8, scoreY + 18, clrWhite, 9);
   _CreateUiLabel("BB_UI_SCORE_LOCAL_L2", _ScoreLine2(g_scoreDraws, g_scoreSignals), x + 8, scoreY + 32, clrGainsboro, 9);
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
   ObjectDelete(0, "BB_UI_SCALPER_SCORE_BOX");
   ObjectDelete(0, "BB_UI_SCALPER_SCORE_TITLE");
   ObjectDelete(0, "BB_UI_SCALPER_SCORE_L1");
   ObjectDelete(0, "BB_UI_SCALPER_SCORE_L2");
   ObjectDelete(0, "BB_UI_SCALPER_SCORE_L3");
   ObjectDelete(0, "BB_UI_SCALPER_SCORE_INFO");
   for(int i = 0; i < BB_PATTERN_SCORE_COUNT; i++)
      ObjectDelete(0, "BB_UI_SCORE_PATTERN_L" + IntegerToString(i));
}

void _DeleteMainControlUi()
{
   ObjectDelete(0, "BB_UI_TITLE");
   ObjectDelete(0, "BB_UI_MODE_TOUCH_RSI");
   ObjectDelete(0, "BB_UI_MODE_TOUCH_PATTERN");
   ObjectDelete(0, "BB_UI_MODE_TOUCH_RSI_PATTERN");
   ObjectDelete(0, "BB_UI_INFO");
   ObjectDelete(0, "BB_UI_TREND_BOX");
   ObjectDelete(0, "BB_UI_TREND_TOGGLE");
   ObjectDelete(0, "BB_UI_INVERT_SIGNAL_TOGGLE");
   ObjectDelete(0, "BB_UI_TREND");
   ObjectDelete(0, "BB_UI_TREND_LOOKBACK_LABEL");
   ObjectDelete(0, "BB_UI_TREND_LOOKBACK_DEC");
   ObjectDelete(0, "BB_UI_TREND_LOOKBACK_INC");
   ObjectDelete(0, "BB_UI_FILTER_PRESET");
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
   ObjectDelete(0, "BB_UI_HAMMER_WICK_INFO");
   ObjectDelete(0, "BB_UI_HAMMER_WICK_LABEL");
   ObjectDelete(0, "BB_UI_HAMMER_WICK_DEC");
   ObjectDelete(0, "BB_UI_HAMMER_WICK_INC");
   ObjectDelete(0, "BB_UI_SKIP_CYCLE_TOGGLE");
   ObjectDelete(0, "BB_UI_SKIP_STATUS_BOX");
   ObjectDelete(0, "BB_UI_SKIP_CYCLE_INFO");
   ObjectDelete(0, "BB_UI_SKIP_STATE");
   ObjectDelete(0, "BB_UI_SKIP_EVAL");
   ObjectDelete(0, "BB_UI_SKIP_ANALYSIS");
   ObjectDelete(0, "BB_UI_SKIP_LAST");
   ObjectDelete(0, "BB_UI_PRECLOSE_TOGGLE");
   ObjectDelete(0, "BB_UI_PRECLOSE_INFO");
   ObjectDelete(0, "BB_UI_NEWS_FILTER_TOGGLE");
   ObjectDelete(0, "BB_UI_NEWS_FILTER_INFO");
   ObjectDelete(0, "BB_UI_SIGNAL_COOLDOWN_TOGGLE");
   ObjectDelete(0, "BB_UI_SIGNAL_COOLDOWN_INFO");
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

void _CreateChartUi()
{
   _RefreshChartUi();
}

void _RefreshChartUi()
{
   g_lastUiRefreshMs = _NowMs();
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
      _RenderLocalScoreUi(InpUiX, InpUiY);
      return;
   }

   int x = InpUiX;
   int y = InpUiY;
   bool touchRsi = (g_signalModeCurrent == BB_SIGNAL_TOUCH_RSI);
   bool touchPattern = (g_signalModeCurrent == BB_SIGNAL_TOUCH_PATTERN);
   bool touchRsiPattern = (g_signalModeCurrent == BB_SIGNAL_TOUCH_RSI_PATTERN);
   _CreateUiLabel("BB_UI_TITLE", "Modo do sinal", x, y, clrWhite, 9);
   _CreateUiButton("BB_UI_MODE_TOUCH_RSI",
      "Toque + RSI",
      x,
      y + 16,
      InpUiButtonW,
      InpUiButtonH,
      (touchRsi ? clrDarkGreen : _GrayColor(45)),
      clrWhite);
   _CreateUiButton("BB_UI_MODE_TOUCH_PATTERN",
      "Toque + Padrao",
      x,
      y + 16 + InpUiButtonH + 4,
      InpUiButtonW,
      InpUiButtonH,
      (touchPattern ? clrDarkGoldenrod : _GrayColor(45)),
      clrWhite);
   _CreateUiButton("BB_UI_MODE_TOUCH_RSI_PATTERN",
      "Toque + RSI + Padrao",
      x,
      y + 16 + (InpUiButtonH + 4) * 2,
      InpUiButtonW,
      InpUiButtonH,
      (touchRsiPattern ? clrDarkBlue : _GrayColor(45)),
      clrWhite);
   _CreateUiButton("BB_UI_INVERT_SIGNAL_TOGGLE",
      (g_invertSignalDirection ? "Inverter sinal: ON" : "Inverter sinal: OFF"),
      x + InpUiButtonW + 18,
      y + 16 + (InpUiButtonH + 4) * 2,
      138,
      InpUiButtonH,
      (g_invertSignalDirection ? clrDarkOrange : _GrayColor(55)),
      clrWhite);
   _CreateUiLabel("BB_UI_INFO",
      (touchRsi ? "Modo atual: toque + RSI" : (touchPattern ? "Modo atual: toque + padrao" : "Modo atual: toque + RSI + padrao")),
      x,
      y + 16 + (InpUiButtonH + 4) * 3 + 2,
      clrSilver,
      8);
   int trendY = y + 16 + (InpUiButtonH + 4) * 3 + 15;
   int trendW = MathMax(InpUiButtonW + 90, 240);
   _CreateUiBox("BB_UI_TREND_BOX", x - 4, trendY - 2, trendW, 20, _GrayColor(25), clrDimGray);
   _CreateUiButton("BB_UI_TREND_TOGGLE",
      (g_useEmaTrendFilter ? "Filtro EMA: ON" : "Filtro EMA: OFF"),
      x + trendW + 6,
      trendY - 1,
      108,
      20,
      (g_useEmaTrendFilter ? clrDarkGreen : _GrayColor(55)),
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
   _CreateUiButton("BB_UI_TREND_LOOKBACK_DEC", "-5", x + trendW + 6, trendY + 21, 50, 18, _GrayColor(60), clrWhite);
   _CreateUiButton("BB_UI_TREND_LOOKBACK_INC", "+5", x + trendW + 64, trendY + 21, 50, 18, _GrayColor(60), clrWhite);
   _CreateUiButton("BB_UI_FILTER_PRESET",
      "Preset ativo: " + _FilterPresetName(g_filterPresetCurrent),
      x,
      trendY + 44,
      InpUiButtonW + 24,
      20,
      _GrayColor(55),
      clrWhite);
   _CreateUiLabel("BB_UI_FILTER_INFO",
      _CurrentFilterConfigText(),
      x + InpUiButtonW + 32,
      trendY + 47,
      clrSilver,
      8);
   _CreateUiLabel("BB_UI_RSI_ACTIVE_INFO", "Ajuste RSI do preset ativo", x + 4, trendY + 66, clrSilver, 8);
   _CreateUiLabel("BB_UI_RSI_PERIOD_LABEL", "Periodo: " + IntegerToString(g_rsiPeriodCurrent), x + 4, trendY + 82, clrWhite, 8);
   _CreateUiButton("BB_UI_RSI_PERIOD_DEC", "-1", x + InpUiButtonW + 32, trendY + 79, 40, 18, _GrayColor(60), clrWhite);
   _CreateUiButton("BB_UI_RSI_PERIOD_INC", "+1", x + InpUiButtonW + 76, trendY + 79, 40, 18, _GrayColor(60), clrWhite);
   _CreateUiLabel("BB_UI_RSI_OS_LABEL", "Sobrevenda: " + DoubleToString(g_rsiOversoldCurrent, 0), x + 4, trendY + 100, clrWhite, 8);
   _CreateUiButton("BB_UI_RSI_OS_DEC", "-1", x + InpUiButtonW + 32, trendY + 97, 40, 18, _GrayColor(60), clrWhite);
   _CreateUiButton("BB_UI_RSI_OS_INC", "+1", x + InpUiButtonW + 76, trendY + 97, 40, 18, _GrayColor(60), clrWhite);
   _CreateUiLabel("BB_UI_RSI_OB_LABEL", "Sobrecompra: " + DoubleToString(g_rsiOverboughtCurrent, 0), x + 4, trendY + 118, clrWhite, 8);
   _CreateUiButton("BB_UI_RSI_OB_DEC", "-1", x + InpUiButtonW + 32, trendY + 115, 40, 18, _GrayColor(60), clrWhite);
   _CreateUiButton("BB_UI_RSI_OB_INC", "+1", x + InpUiButtonW + 76, trendY + 115, 40, 18, _GrayColor(60), clrWhite);
   _CreateUiLabel("BB_UI_BAND_ACTIVE_INFO", "Ajuste da banda do preset ativo", x + 4, trendY + 136, clrSilver, 8);
   _CreateUiLabel("BB_UI_BAND_NEAR_LABEL", "Quase toque: " + IntegerToString(g_bandNearToleranceCurrent), x + 4, trendY + 152, clrWhite, 8);
   _CreateUiButton("BB_UI_BAND_NEAR_DEC", "-1", x + InpUiButtonW + 32, trendY + 149, 40, 18, _GrayColor(60), clrWhite);
   _CreateUiButton("BB_UI_BAND_NEAR_INC", "+1", x + InpUiButtonW + 76, trendY + 149, 40, 18, _GrayColor(60), clrWhite);
   _CreateUiLabel("BB_UI_BAND_PEN_LABEL", "Penetr. minima: " + IntegerToString(g_bandMinPenetrationCurrent), x + 4, trendY + 170, clrWhite, 8);
   _CreateUiButton("BB_UI_BAND_PEN_DEC", "-1", x + InpUiButtonW + 32, trendY + 167, 40, 18, _GrayColor(60), clrWhite);
   _CreateUiButton("BB_UI_BAND_PEN_INC", "+1", x + InpUiButtonW + 76, trendY + 167, 40, 18, _GrayColor(60), clrWhite);
   _CreateUiLabel("BB_UI_HAMMER_WICK_INFO", "Pavio oposto martelo/estrela", x + 4, trendY + 188, clrSilver, 8);
   _CreateUiLabel("BB_UI_HAMMER_WICK_LABEL", "Aceitacao: " + DoubleToString(g_oppositeShadowMaxBodyRatioCurrent * 100.0, 0) + "%", x + 4, trendY + 204, clrWhite, 8);
   _CreateUiButton("BB_UI_HAMMER_WICK_DEC", "-5%", x + InpUiButtonW + 22, trendY + 201, 50, 18, _GrayColor(60), clrWhite);
   _CreateUiButton("BB_UI_HAMMER_WICK_INC", "+5%", x + InpUiButtonW + 76, trendY + 201, 50, 18, _GrayColor(60), clrWhite);
   _CreateUiButton("BB_UI_SKIP_CYCLE_TOGGLE",
      (g_skipUntilLossEnabled ? "Aguardar perda: ON" : "Aguardar perda: OFF"),
      x,
      trendY + 224,
      InpUiButtonW + 24,
      20,
      (g_skipUntilLossEnabled ? clrDarkGreen : _GrayColor(55)),
      clrWhite);
   int skipBoxX = x + InpUiButtonW + 18;
   int skipBoxY = y + 16;
   _CreateUiBox("BB_UI_SKIP_STATUS_BOX", skipBoxX - 6, skipBoxY - 2, 230, 72, _GrayColor(25), clrDimGray);
   _CreateUiLabel("BB_UI_SKIP_CYCLE_INFO", _SkipCycleStatusLine1(), skipBoxX, skipBoxY + 1, clrWhite, 8);
   _CreateUiLabel("BB_UI_SKIP_STATE", _SkipCycleStatusLine2(), skipBoxX, skipBoxY + 15, _SkipCycleStateColor(), 8);
   _CreateUiLabel("BB_UI_SKIP_EVAL", _SkipCycleStatusLine3(), skipBoxX, skipBoxY + 29, _SkipCycleEvalColor(), 8);
   _CreateUiLabel("BB_UI_SKIP_ANALYSIS", _SkipCycleStatusLine4(), skipBoxX, skipBoxY + 43, clrWhite, 8);
   _CreateUiLabel("BB_UI_SKIP_LAST", _SkipCycleStatusLine5(), skipBoxX, skipBoxY + 57, clrSilver, 8);
   _CreateUiButton("BB_UI_PRECLOSE_TOGGLE",
      (g_preCloseEnabled ? "Entrada antecip.: ON" : "Entrada antecip.: OFF"),
      x,
      trendY + 248,
      InpUiButtonW + 24,
      20,
      (g_preCloseEnabled ? clrDarkGreen : _GrayColor(55)),
      clrWhite);
   _CreateUiLabel("BB_UI_PRECLOSE_INFO",
      _PreCloseStatusText(),
      x + InpUiButtonW + 32,
      trendY + 251,
      clrSilver,
      8);
   _CreateUiButton("BB_UI_NEWS_FILTER_TOGGLE",
      (g_enableNewsFilter ? "Filtro noticias: ON" : "Filtro noticias: OFF"),
      x,
      trendY + 272,
      InpUiButtonW + 24,
      20,
      (g_enableNewsFilter ? clrDarkGreen : _GrayColor(55)),
      clrWhite);
   _CreateUiLabel("BB_UI_NEWS_FILTER_INFO",
      "Bloqueia sinais em noticias EUR/USD 3 estrelas",
      x + InpUiButtonW + 32,
      trendY + 275,
      clrSilver,
      8);

   _CreateUiButton("BB_UI_SIGNAL_COOLDOWN_TOGGLE",
      (g_enableSignalCooldown ? "Pausa entre sinais: ON" : "Pausa entre sinais: OFF"),
      x,
      trendY + 296,
      InpUiButtonW + 24,
      20,
      (g_enableSignalCooldown ? clrDarkGreen : _GrayColor(55)),
      clrWhite);
   _CreateUiLabel("BB_UI_SIGNAL_COOLDOWN_INFO",
      "Espera " + IntegerToString(MathMax(0, InpMinMinutesBetweenSignals)) + " min antes de repetir sinal no ativo",
      x + InpUiButtonW + 32,
      trendY + 299,
      clrSilver,
      8);
   _CreateUiButton("BB_UI_NEXT_CANDLE_COLOR_TOGGLE",
      (g_nextCandleColorConfirmEnabled ? "Confirmar prox. vela: ON" : "Confirmar prox. vela: OFF"),
      x,
      trendY + 320,
      InpUiButtonW + 24,
      20,
      (g_nextCandleColorConfirmEnabled ? clrDarkGreen : _GrayColor(55)),
      clrWhite);
   _CreateUiLabel("BB_UI_NEXT_CANDLE_COLOR_INFO",
      _NextCandleColorConfirmStatusText(),
      x + InpUiButtonW + 32,
      trendY + 323,
      clrSilver,
      8);

   int patternY = y + 16 + (InpUiButtonH + 4) * 3 + 358;
   int patternW = MathMax(68, (InpUiButtonW / 2) - 4);
   int gap = 4;
   _CreateUiLabel("BB_UI_PATTERNS_TITLE", "Padroes ligados", x, patternY, clrWhite, 9);
   patternY += 16;
   _CreatePatternToggleButton("BB_UI_PAT_BULL_ENG", "Engolfo Alta", x, patternY, patternW, g_enableBullishEngulfing, true);
   _CreatePatternToggleButton("BB_UI_PAT_BEAR_ENG", "Engolfo Baixa", x + patternW + gap, patternY, patternW, g_enableBearishEngulfing, false);
   patternY += InpUiButtonH + 4;
   _CreatePatternToggleButton("BB_UI_PAT_HARAMI_ALTA", "Harami Alta", x, patternY, patternW, g_enableHaramiAlta, true);
   _CreatePatternToggleButton("BB_UI_PAT_HARAMI_BAIXA", "Harami Baixa", x + patternW + gap, patternY, patternW, g_enableHaramiBaixa, false);
   patternY += InpUiButtonH + 4;
   _CreatePatternToggleButton("BB_UI_PAT_HAMMER", "Martelo", x, patternY, patternW, g_enableHammer, true);
   _CreatePatternToggleButton("BB_UI_PAT_STAR", "Estrela", x + patternW + gap, patternY, patternW, g_enableShootingStar, false);
   patternY += InpUiButtonH + 4;
   _CreatePatternToggleButton("BB_UI_PAT_DOJI", "Doji", x, patternY, patternW, g_enableDoji, true);
   _CreatePatternToggleButton("BB_UI_PAT_PIERCING", "Piercing", x + patternW + gap, patternY, patternW, g_enablePiercingLine, true);
   patternY += InpUiButtonH + 4;
   _CreatePatternToggleButton("BB_UI_PAT_DARK", "Nuvem Negra", x, patternY, patternW, g_enableDarkCloudCover, false);
   _CreatePatternToggleButton("BB_UI_PAT_MORNING", "Estrela Manha", x + patternW + gap, patternY, patternW, g_enableMorningStar, true);
   patternY += InpUiButtonH + 4;
   _CreatePatternToggleButton("BB_UI_PAT_EVENING", "Estrela Noite", x, patternY, patternW, g_enableEveningStar, false);

   if(InpEnableScorePanel)
   {
      int scoreY = patternY + InpUiButtonH + 10;
      int panelW = MathMax(InpUiButtonW + 55, 210);
      int panelH = 50;
      _CreateUiBox("BB_UI_SCORE_LOCAL_BOX", x - 4, scoreY - 2, panelW, panelH, _GrayColor(20), clrDimGray);
      _CreateUiLabel("BB_UI_SCORE_LOCAL_TITLE", "Placar do ativo sinal base", x + 4, scoreY + 2, clrWhite, 9);
      _CreateUiLabel("BB_UI_SCORE_LOCAL_L1", _ScoreLine1(g_scoreWins, g_scoreLosses), x + 8, scoreY + 18, clrWhite, 9);
      _CreateUiLabel("BB_UI_SCORE_LOCAL_L2", _ScoreLine2(g_scoreDraws, g_scoreSignals), x + 8, scoreY + 32, clrGainsboro, 9);

      int globalY = scoreY + panelH + 8;
      int gw = 0, gl = 0, gd = 0, gs = 0;
      _GetGlobalScores(gw, gl, gd, gs);
      _CreateUiBox("BB_UI_SCORE_GLOBAL_BOX", x - 4, globalY - 2, panelW, panelH, _GrayColor(20), clrDimGray);
      _CreateUiLabel("BB_UI_SCORE_GLOBAL_TITLE", "Placar geral sinal base", x + 4, globalY + 2, clrWhite, 9);
      _CreateUiLabel("BB_UI_SCORE_GLOBAL_L1", _ScoreLine1(gw, gl), x + 8, globalY + 18, clrWhite, 9);
      _CreateUiLabel("BB_UI_SCORE_GLOBAL_L2", _GlobalScoreLine2(gw, gl, gd, gs), x + 8, globalY + 32, clrGainsboro, 9);

      int patternWins[BB_PATTERN_SCORE_COUNT];
      int patternLosses[BB_PATTERN_SCORE_COUNT];
      int patternDraws[BB_PATTERN_SCORE_COUNT];
      int patternSignals[BB_PATTERN_SCORE_COUNT];
      _GetGlobalPatternScores(patternWins, patternLosses, patternDraws, patternSignals);

      int patternGlobalY = globalY + panelH + 8;
      int patternPanelW = MathMax(InpUiButtonW + 120, 275);
      int visiblePatternLines = 0;
      for(int i = 0; i < BB_PATTERN_SCORE_COUNT; i++)
      {
         if(patternSignals[i] > 0)
            visiblePatternLines++;
      }
      int patternPanelH = 36 + MathMax(1, visiblePatternLines) * 14;
      _CreateUiBox("BB_UI_SCORE_PATTERN_BOX", x - 4, patternGlobalY - 2, patternPanelW, patternPanelH, _GrayColor(20), clrDimGray);
      _CreateUiLabel("BB_UI_SCORE_PATTERN_TITLE", "Placar geral por padrao", x + 4, patternGlobalY + 2, clrWhite, 9);

      int lineY = patternGlobalY + 18;
      int lineIndex = 0;
      ObjectDelete(0, "BB_UI_SCORE_PATTERN_EMPTY");
      for(int p = 0; p < BB_PATTERN_SCORE_COUNT; p++)
      {
         if(patternSignals[p] <= 0)
            continue;
         _CreateUiLabel("BB_UI_SCORE_PATTERN_L" + IntegerToString(lineIndex),
            _PatternScoreLine(p, patternWins[p], patternLosses[p], patternDraws[p], patternSignals[p]),
            x + 8,
            lineY,
            clrGainsboro,
            8);
         lineY += 14;
         lineIndex++;
      }
      if(lineIndex == 0)
         _CreateUiLabel("BB_UI_SCORE_PATTERN_EMPTY", "Aguardando sinais por padrao", x + 8, lineY, clrSilver, 8);
      for(int extra = lineIndex; extra < BB_PATTERN_SCORE_COUNT; extra++)
         ObjectDelete(0, "BB_UI_SCORE_PATTERN_L" + IntegerToString(extra));

      int scalperX = 150;
      int scalperY = 12;
      int scalperW = 340;
      int sgRows = _ScalperMgmtSummaryRowCount(4);
      int scalperH = 106 + (sgRows * 12);
      _CreateUiBoxCorner("BB_UI_SCALPER_SCORE_BOX", scalperX, scalperY, scalperW, scalperH, CORNER_RIGHT_UPPER, _GrayColor(20), clrDimGray);
      _CreateUiLabelCorner("BB_UI_SCALPER_SCORE_TITLE", "Placar operacional TP/SL", scalperX + 6, scalperY + 2, CORNER_RIGHT_UPPER, clrWhite, 9);
      _CreateUiLabelCorner("BB_UI_SCALPER_SCORE_L1", _ScoreLine1(g_scalperScoreWins, g_scalperScoreLosses), scalperX + 10, scalperY + 18, CORNER_RIGHT_UPPER, clrWhite, 9);
      _CreateUiLabelCorner("BB_UI_SCALPER_SCORE_L2", _ScoreLine2(g_scalperScoreDraws, g_scalperScoreSignals), scalperX + 10, scalperY + 32, CORNER_RIGHT_UPPER, clrGainsboro, 9);
      _CreateUiLabelCorner("BB_UI_SCALPER_SCORE_L3", "Max loss seq.: " + IntegerToString(g_scalperMaxLossStreak), scalperX + 10, scalperY + 46, CORNER_RIGHT_UPPER, clrOrange, 9);
      _CreateUiLabelCorner("BB_UI_SCALPER_SCORE_L4", _ScalperMgmtStatusText(), scalperX + 10, scalperY + 60, CORNER_RIGHT_UPPER, clrKhaki, 8);
      _CreateUiLabelCorner("BB_UI_SCALPER_SCORE_L5", _ScalperMgmtExtremesText(), scalperX + 10, scalperY + 74, CORNER_RIGHT_UPPER, clrLightSkyBlue, 8);
      int sgStartY = scalperY + 88;
      int row = 0;
      for(row = 0; row < sgRows && row < 32; row++)
      {
         string sgText = _ScalperMgmtLevelSummaryText(row * 4, 4);
         _CreateUiLabelCorner("BB_UI_SCALPER_SCORE_SG" + IntegerToString(row), sgText, scalperX + 10, sgStartY + (row * 12), CORNER_RIGHT_UPPER, clrPaleGreen, 8);
      }
      for(int clearRow = row; clearRow < 32; clearRow++)
         ObjectDelete(0, "BB_UI_SCALPER_SCORE_SG" + IntegerToString(clearRow));
      _CreateUiLabelCorner("BB_UI_SCALPER_SCORE_L6", "", scalperX + 10, scalperY + 86, CORNER_RIGHT_UPPER, clrPaleGreen, 8);
      _CreateUiLabelCorner("BB_UI_SCALPER_SCORE_L7", "", scalperX + 10, scalperY + 98, CORNER_RIGHT_UPPER, clrPaleGreen, 8);
      _CreateUiLabelCorner("BB_UI_SCALPER_SCORE_INFO",
         "Modo: " + string(InpEnableScalperMode ? "ON" : "OFF") +
         " | TP " + _ScalperRiskModeText(InpScalperUseAtrTakeProfit, InpScalperAtrTakeProfitMultiplier, InpScalperTakeProfitPoints) +
         " | SL " + _ScalperRiskModeText(InpScalperUseAtrStopLoss, InpScalperAtrStopLossMultiplier, InpScalperStopLossPoints) +
         " | Lot " + _ScalperLotModeText() +
         " | INV " + string(InpScalperInvertDirection ? "ON" : "OFF") +
         " | Sinal " + _ScalperOppositeSignalModeText(),
         scalperX + 10,
         sgStartY + (sgRows * 12),
         CORNER_RIGHT_UPPER,
         clrSilver,
         8);
   }
   else
      _DeleteScoreUi();
}

void _DeleteChartUi()
{
   ObjectDelete(0, "BB_UI_TITLE");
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
   ObjectDelete(0, "BB_UI_HAMMER_WICK_INFO");
   ObjectDelete(0, "BB_UI_HAMMER_WICK_LABEL");
   ObjectDelete(0, "BB_UI_HAMMER_WICK_DEC");
   ObjectDelete(0, "BB_UI_HAMMER_WICK_INC");
   ObjectDelete(0, "BB_UI_SKIP_CYCLE_TOGGLE");
   ObjectDelete(0, "BB_UI_SKIP_STATUS_BOX");
   ObjectDelete(0, "BB_UI_SKIP_CYCLE_INFO");
   ObjectDelete(0, "BB_UI_SKIP_STATE");
   ObjectDelete(0, "BB_UI_SKIP_EVAL");
   ObjectDelete(0, "BB_UI_SKIP_ANALYSIS");
   ObjectDelete(0, "BB_UI_SKIP_LAST");
   ObjectDelete(0, "BB_UI_PRECLOSE_TOGGLE");
   ObjectDelete(0, "BB_UI_PRECLOSE_INFO");
   ObjectDelete(0, "BB_UI_NEWS_FILTER_TOGGLE");
   ObjectDelete(0, "BB_UI_NEWS_FILTER_INFO");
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
   _DeleteScoreUi();
}

void _RebuildSignalVisuals()
{
   _DeleteObjectsByPrefix("BB_SIG_");
   _DeleteObjectsByPrefix("BB_PAT_");
   _DeleteObjectsByPrefix("BB_TOUCH_");
   _DeleteObjectsByPrefix("BB_NEWS_");
   _ResetLocalScores();
   _UpdateBollingerVisuals();
   if(InpBackfillVisualsOnInit)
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
   if(InpEnableLog)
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
   if(shared < (int)BB_SIGNAL_TOUCH_RSI || shared > (int)BB_SIGNAL_TOUCH_RSI_PATTERN)
      shared = (int)InpSignalMode;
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
          " | Quase toque: " + IntegerToString(g_bandNearToleranceCurrent) +
          " | Penetr. minima: " + IntegerToString(g_bandMinPenetrationCurrent));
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

string _SharedHammerOppositeShadowRatioKey()
{
   return("BB_CFG_HAMMER_OPPOSITE_RATIO");
}

double _ClampRsiOversoldValue(double value, double overboughtValue)
{
   double maxAllowed = MathMin(49.0, overboughtValue - 1.0);
   return(MathMax(1.0, MathMin(maxAllowed, value)));
}

double _ClampRsiOverboughtValue(double value, double oversoldValue)
{
   double minAllowed = MathMax(51.0, oversoldValue + 1.0);
   return(MathMin(99.0, MathMax(minAllowed, value)));
}

double _ClampHammerOppositeShadowRatio(double value)
{
   return(MathMax(0.05, MathMin(1.00, value)));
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

bool _LoadSharedHammerShadowSettings()
{
   string key = _SharedHammerOppositeShadowRatioKey();
   double current = _ClampHammerOppositeShadowRatio(g_oppositeShadowMaxBodyRatioCurrent);
   if(!GlobalVariableCheck(key))
   {
      GlobalVariableSet(key, current);
      return(false);
   }
   double shared = _ClampHammerOppositeShadowRatio(GlobalVariableGet(key));
   if(MathAbs(shared - current) <= 0.0001) return(false);
   g_oppositeShadowMaxBodyRatioCurrent = shared;
   return(true);
}

string _SkipCycleStateLabel(int st)
{
   if(st == BB_SKIP_SEND_NEXT) return("LIBERAR PROXIMO");
   return("AGUARDANDO PERDA");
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
   GlobalVariableSet(_SharedSkipCycleStateKey(), (double)st);
}

int _SkipCycleNextStateFromResult(string resultValue)
{
   string resultNorm = _ToLower(_Trim(resultValue));
   if(resultNorm == "loss") return(BB_SKIP_SEND_NEXT);
   return(BB_SKIP_WAIT_LOSS);
}

string _SkipCycleStatusText()
{
   if(!g_skipUntilLossEnabled) return("Aguardar perda: OFF");
   return("Aguardar perda: ON | " + _SkipCycleStateLabel(_GetSkipCycleState()) +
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
   return(g_pendingActive || g_skipPendingActive || g_galePendingActive);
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
   return("Aguardar perda: " + (g_skipUntilLossEnabled ? "ON" : "OFF"));
}

string _SkipCycleStatusLine2()
{
   if(!g_skipUntilLossEnabled) return("Estado: NORMAL");
   return("Estado geral: " + _SkipCycleStateLabel(_GetSkipCycleState()));
}

color _SkipCycleStateColor()
{
   if(!g_skipUntilLossEnabled) return(clrSilver);
   return(_GetSkipCycleState() == BB_SKIP_SEND_NEXT ? clrLime : clrTomato);
}

string _SkipCycleStatusLine3()
{
   bool localPending = _AnyEvaluationPendingLocal();
   bool sharedPending = _SharedSkipCyclePendingActive();
   string line = "Avaliando: " + ((localPending || sharedPending) ? "SIM" : "NAO");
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
   return("Entrada antecipada: " + (g_preCloseEnabled ? "ON" : "OFF") +
          " | Antecedencia: " + IntegerToString(MathMax(1, InpPreCloseLeadSeconds)) + "s");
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

void _CreatePatternToggleButton(string buttonName, string text, int x, int y, int w, bool enabled, bool bullishBias)
{
   color bg = _GrayColor(45);
   if(enabled)
      bg = (bullishBias ? clrDarkGreen : clrFireBrick);
   _CreateUiButton(buttonName, text, x, y, w, InpUiButtonH, bg, clrWhite);
}

void _LoadPatternTogglesFromInputs()
{
   g_enableBullishEngulfing = InpEnableBullishEngulfing;
   g_enableBearishEngulfing = InpEnableBearishEngulfing;
   g_enableHaramiAlta = InpEnableHaramiAlta;
   g_enableHaramiBaixa = InpEnableHaramiBaixa;
   g_enableHammer = InpEnableHammer;
   g_enableShootingStar = InpEnableShootingStar;
   g_enableDoji = InpEnableDoji;
   g_enablePiercingLine = InpEnablePiercingLine;
   g_enableDarkCloudCover = InpEnableDarkCloudCover;
   g_enableMorningStar = InpEnableMorningStar;
   g_enableEveningStar = InpEnableEveningStar;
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

bool _HandlePatternToggleClick(string objName)
{
   if(objName == "BB_UI_PAT_BULL_ENG")
   {
      _TogglePatternFlag(g_enableBullishEngulfing, "engolfo de alta");
      return(true);
   }
   if(objName == "BB_UI_PAT_BEAR_ENG")
   {
      _TogglePatternFlag(g_enableBearishEngulfing, "engolfo de baixa");
      return(true);
   }
   if(objName == "BB_UI_PAT_HARAMI_ALTA")
   {
      _TogglePatternFlag(g_enableHaramiAlta, "harami de alta");
      return(true);
   }
   if(objName == "BB_UI_PAT_HARAMI_BAIXA")
   {
      _TogglePatternFlag(g_enableHaramiBaixa, "harami de baixa");
      return(true);
   }
   if(objName == "BB_UI_PAT_HAMMER")
   {
      _TogglePatternFlag(g_enableHammer, "martelo");
      return(true);
   }
   if(objName == "BB_UI_PAT_STAR")
   {
      _TogglePatternFlag(g_enableShootingStar, "estrela cadente");
      return(true);
   }
   if(objName == "BB_UI_PAT_DOJI")
   {
      _TogglePatternFlag(g_enableDoji, "doji");
      return(true);
   }
   if(objName == "BB_UI_PAT_PIERCING")
   {
      _TogglePatternFlag(g_enablePiercingLine, "piercing line");
      return(true);
   }
   if(objName == "BB_UI_PAT_DARK")
   {
      _TogglePatternFlag(g_enableDarkCloudCover, "dark cloud cover");
      return(true);
   }
   if(objName == "BB_UI_PAT_MORNING")
   {
      _TogglePatternFlag(g_enableMorningStar, "morning star");
      return(true);
   }
   if(objName == "BB_UI_PAT_EVENING")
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
   if(InpEnableLog)
      Print("UI: padrao ", label, " = ", (flag ? "ON" : "OFF"));
   _BumpGlobalScoreRevision();
   _RebuildSignalVisuals();
   _BroadcastConfigRefresh();
}

void _ToggleTrendFilter()
{
   g_useEmaTrendFilter = !g_useEmaTrendFilter;
   GlobalVariableSet(_SharedTrendFilterEnabledKey(), (g_useEmaTrendFilter ? 1.0 : 0.0));
   if(InpEnableLog)
      Print("UI: filtro EMA = ", (g_useEmaTrendFilter ? "ON" : "OFF"));
   _BumpGlobalScoreRevision();
   _RebuildSignalVisuals();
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
   if(InpEnableLog)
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
   if(InpEnableLog)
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
   if(InpEnableLog)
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
   if(InpEnableLog)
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
   if(InpEnableLog)
      Print("UI: Banda ", _FilterPresetName(g_filterPresetCurrent), " aprox=", g_bandNearToleranceCurrent,
            " pen=", g_bandMinPenetrationCurrent);
   _BumpGlobalScoreRevision();
   _RebuildSignalVisuals();
   _BroadcastConfigRefresh();
}

void _AdjustHammerOppositeShadowRatio(double delta)
{
   double nextValue = _ClampHammerOppositeShadowRatio(g_oppositeShadowMaxBodyRatioCurrent + delta);
   if(MathAbs(nextValue - g_oppositeShadowMaxBodyRatioCurrent) <= 0.0001)
   {
      _RefreshChartUi();
      return;
   }
   g_oppositeShadowMaxBodyRatioCurrent = nextValue;
   GlobalVariableSet(_SharedHammerOppositeShadowRatioKey(), g_oppositeShadowMaxBodyRatioCurrent);
   if(InpEnableLog)
      Print("UI: pavio oposto martelo/estrela = ", DoubleToString(g_oppositeShadowMaxBodyRatioCurrent * 100.0, 0), "% do corpo");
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

string _SharedFilterPresetKey()
{
   return("BB_CFG_FILTER_PRESET");
}

string _SharedPatternToggleMaskKey()
{
   return("BB_CFG_PATTERN_MASK");
}

string _SharedSkipUntilLossEnabledKey()
{
   return("BB_CFG_SKIP_UNTIL_LOSS_ENABLED");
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

string _SharedNewsFilterEnabledKey()
{
   return("BB_CFG_NEWS_FILTER_ENABLED");
}

string _SharedSignalCooldownEnabledKey()
{
   return("BB_CFG_SIGNAL_COOLDOWN_ENABLED");
}

string _SharedInvertSignalDirectionKey()
{
   return("BB_CFG_INVERT_SIGNAL_DIRECTION");
}

string _SharedNextCandleColorConfirmEnabledKey()
{
   return("BB_CFG_NEXT_CANDLE_COLOR_CONFIRM_ENABLED");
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
   if(shared != (int)BB_FILTER_PRESET_M5 && shared != (int)BB_FILTER_PRESET_M15)
      shared = (int)InpFilterPreset;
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
   bool current = g_skipUntilLossEnabled;
   if(!GlobalVariableCheck(key))
   {
      GlobalVariableSet(key, (current ? 1.0 : 0.0));
      return(false);
   }

   bool shared = (MathRound(GlobalVariableGet(key)) != 0);
   if(shared == current) return(false);
   g_skipUntilLossEnabled = shared;
   if(!g_skipUntilLossEnabled)
   {
      _ClearLocalSkipCyclePending();
      _ClearSharedSkipCyclePending();
      _SetSkipCycleState(BB_SKIP_WAIT_LOSS);
   }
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

bool _LoadSharedNewsFilterEnabled()
{
   string key = _SharedNewsFilterEnabledKey();
   bool current = g_enableNewsFilter;
   if(!GlobalVariableCheck(key))
   {
      GlobalVariableSet(key, (current ? 1.0 : 0.0));
      return(false);
   }

   bool shared = (MathRound(GlobalVariableGet(key)) != 0);
   if(shared == current) return(false);
   g_enableNewsFilter = shared;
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
   GlobalVariableSet(_SharedSkipCyclePendingKey(), (double)activeUntil);
}

void _ToggleFilterPreset()
{
   ENUM_BB_FILTER_PRESET nextPreset = (g_filterPresetCurrent == BB_FILTER_PRESET_M15 ? BB_FILTER_PRESET_M5 : BB_FILTER_PRESET_M15);
   _ApplyFilterPreset(nextPreset);
   GlobalVariableSet(_SharedFilterPresetKey(), (double)g_filterPresetCurrent);
   if(InpEnableLog)
      Print("UI: preset de filtros = ", _FilterPresetName(g_filterPresetCurrent),
            " | ", _CurrentFilterConfigText());
   _BumpGlobalScoreRevision();
   _RebuildSignalVisuals();
   _BroadcastConfigRefresh();
}

void _ToggleInvertSignalDirection()
{
   g_invertSignalDirection = !g_invertSignalDirection;
   GlobalVariableSet(_SharedInvertSignalDirectionKey(), (g_invertSignalDirection ? 1.0 : 0.0));
   if(InpEnableLog)
      Print("UI: inversao do sinal base = ", (g_invertSignalDirection ? "ON" : "OFF"));
   _BumpGlobalScoreRevision();
   _RebuildSignalVisuals();
   _BroadcastConfigRefresh();
}

void _ToggleSkipUntilLossCycle()
{
   g_skipUntilLossEnabled = !g_skipUntilLossEnabled;
   GlobalVariableSet(_SharedSkipUntilLossEnabledKey(), (g_skipUntilLossEnabled ? 1.0 : 0.0));
   if(g_skipUntilLossEnabled)
      _SetSkipCycleState(BB_SKIP_WAIT_LOSS);
   else
   {
      _SetSkipCycleState(BB_SKIP_WAIT_LOSS);
      _ClearSharedSkipCyclePending();
      _ClearLocalSkipCyclePending();
   }
   if(InpEnableLog)
      Print("UI: skip loss = ", (g_skipUntilLossEnabled ? "ON" : "OFF"),
            " | estado=", _SkipCycleStateLabel(_GetSkipCycleState()));
   _BumpGlobalScoreRevision();
   _RebuildSignalVisuals();
   _BroadcastConfigRefresh();
}

void _TogglePreClose()
{
   g_preCloseEnabled = !g_preCloseEnabled;
   GlobalVariableSet(_SharedPreCloseEnabledKey(), (g_preCloseEnabled ? 1.0 : 0.0));
   if(InpEnableLog)
      Print("UI: pre-close = ", (g_preCloseEnabled ? "ON" : "OFF"),
            " | lead=", IntegerToString(MathMax(1, InpPreCloseLeadSeconds)), "s");
   _BumpGlobalScoreRevision();
   _RebuildSignalVisuals();
   _BroadcastConfigRefresh();
}

void _ToggleNewsFilter()
{
   g_enableNewsFilter = !g_enableNewsFilter;
   GlobalVariableSet(_SharedNewsFilterEnabledKey(), (g_enableNewsFilter ? 1.0 : 0.0));
   if(InpEnableLog)
      Print("UI: filtro de noticias = ", (g_enableNewsFilter ? "ON" : "OFF"),
            " | janela=", IntegerToString(MathMax(0, InpNewsBlockBeforeMinutes)),
            "/", IntegerToString(MathMax(0, InpNewsBlockAfterMinutes)), " min");
   _BumpGlobalScoreRevision();
   _RebuildSignalVisuals();
   _BroadcastConfigRefresh();
}

void _ToggleSignalCooldown()
{
   g_enableSignalCooldown = !g_enableSignalCooldown;
   GlobalVariableSet(_SharedSignalCooldownEnabledKey(), (g_enableSignalCooldown ? 1.0 : 0.0));
   if(InpEnableLog)
      Print("UI: cooldown entre sinais = ", (g_enableSignalCooldown ? "ON" : "OFF"),
            " | min=", IntegerToString(MathMax(0, InpMinMinutesBetweenSignals)));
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
   if(InpEnableLog)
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
   if(InpEnableLog)
      Print("UI: candles da tendencia = ", g_trendSlopeLookbackCurrent);
   _BumpGlobalScoreRevision();
   _RebuildSignalVisuals();
   _BroadcastConfigRefresh();
}

void _DeleteObjectsByPrefix(string prefix)
{
   int total = ObjectsTotal(0, -1, -1);
   for(int i = total - 1; i >= 0; i--)
   {
      string objectName = ObjectName(0, i, -1, -1);
      if(StringFind(objectName, prefix) == 0)
         ObjectDelete(0, objectName);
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
   ObjectDelete(0, "BB_UI_SCALPER_SCORE_BOX");
   ObjectDelete(0, "BB_UI_SCALPER_SCORE_TITLE");
   ObjectDelete(0, "BB_UI_SCALPER_SCORE_L1");
   ObjectDelete(0, "BB_UI_SCALPER_SCORE_L2");
   ObjectDelete(0, "BB_UI_SCALPER_SCORE_L3");
   ObjectDelete(0, "BB_UI_SCALPER_SCORE_L4");
   ObjectDelete(0, "BB_UI_SCALPER_SCORE_L5");
   ObjectDelete(0, "BB_UI_SCALPER_SCORE_L6");
   ObjectDelete(0, "BB_UI_SCALPER_SCORE_L7");
   ObjectDelete(0, "BB_UI_SCALPER_SCORE_INFO");
   for(int i = 0; i < 32; i++)
      ObjectDelete(0, "BB_UI_SCALPER_SCORE_SG" + IntegerToString(i));
   for(int i = 0; i < BB_PATTERN_SCORE_COUNT; i++)
      ObjectDelete(0, "BB_UI_SCORE_PATTERN_L" + IntegerToString(i));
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
   ArrayResize(g_scalperBacktestDateKeys, 0);
   ArrayResize(g_scalperBacktestDateWins, 0);
   ArrayResize(g_scalperBacktestDateLosses, 0);
   ArrayResize(g_scalperBacktestDateDraws, 0);
   ArrayResize(g_scalperBacktestYearKeys, 0);
   ArrayResize(g_scalperBacktestYearWins, 0);
   ArrayResize(g_scalperBacktestYearLosses, 0);
   ArrayResize(g_scalperBacktestYearDraws, 0);
   ArrayResize(g_scalperMgmtLevelCounts, 0);
   g_backtestFirstResultTs = 0;
   g_backtestLastResultTs = 0;
   g_scalperScoreWins = 0;
   g_scalperScoreLosses = 0;
   g_scalperScoreDraws = 0;
   g_scalperScoreSignals = 0;
   g_scalperCurrentLossStreak = 0;
   g_scalperMaxLossStreak = 0;
   g_scalperMgmtLevel = 1;
   g_scalperMgmtHand = 1;
   g_scalperMgmtCycleHadLoss = false;
   g_scalperMgmtLossSumMoney = 0.0;
   g_scalperMgmtNextRiskMoney = 0.0;
   g_scalperMgmtNextLots = 0.0;
   g_scalperMgmtHighestLevelReached = 0;
   g_scalperMgmtHighestLotsReached = 0.0;
   g_scalperMgmtPendingEntry = false;
   g_scalperMgmtPendingStakeMoney = 0.0;
   g_scalperMgmtPendingProfitMoney = 0.0;
   g_scalperMgmtPendingLots = 0.0;
   g_scalperMgmtPendingLevel = 1;
   g_scalperMgmtPendingHand = 1;
   ArrayResize(g_scalperTpPositionIds, 0);
   ArrayResize(g_scalperMgmtPositionIds, 0);
   ArrayResize(g_scalperMgmtPositionStakeMoney, 0);
   ArrayResize(g_scalperMgmtPositionProfitMoney, 0);
   ArrayResize(g_scalperMgmtPositionLots, 0);
   ArrayResize(g_scalperMgmtPositionLevels, 0);
   ArrayResize(g_scalperMgmtPositionHands, 0);
   ArrayResize(g_scalperMgmtLevelSessionPnL, 0);
   for(int i = 0; i < BB_PATTERN_SCORE_COUNT; i++)
   {
      g_patternWins[i] = 0;
      g_patternLosses[i] = 0;
      g_patternDraws[i] = 0;
      g_patternSignals[i] = 0;
   }
}

void _EnsureScalperMgmtLevelCountsSize()
{
   int desired = MathMax(1, _ScalperMgmtMaxLevels());
   int current = ArraySize(g_scalperMgmtLevelCounts);
   if(current >= desired)
      return;
   ArrayResize(g_scalperMgmtLevelCounts, desired);
   for(int i = current; i < desired; i++)
      g_scalperMgmtLevelCounts[i] = 0;
}

void _RegisterScalperMgmtLevelCount(int displayLevel)
{
   if(!_ScalperMgmtEnabled())
      return;
   int levelIndex = MathMax(0, displayLevel);
   _EnsureScalperMgmtLevelCountsSize();
   if(levelIndex >= ArraySize(g_scalperMgmtLevelCounts))
      return;
   g_scalperMgmtLevelCounts[levelIndex]++;
}

string _ScalperMgmtLevelSummaryText(int startLevel, int maxItems)
{
   if(!_ScalperMgmtEnabled() || MQLInfoInteger(MQL_TESTER) == 0)
      return("");

   _EnsureScalperMgmtLevelCountsSize();
   int totalLevels = ArraySize(g_scalperMgmtLevelCounts);
   if(startLevel < 0 || startLevel >= totalLevels || maxItems <= 0)
      return("");

   string text = "Niveis: ";
   bool hasAny = false;
   int limit = MathMin(totalLevels, startLevel + maxItems);
   for(int level = startLevel; level < limit; level++)
   {
      if(hasAny)
         text += " | ";
      text += "L" + IntegerToString(level) + " " + IntegerToString(g_scalperMgmtLevelCounts[level]);
      hasAny = true;
   }
   return(hasAny ? text : "");
}

int _ScalperMgmtSummaryRowCount(int itemsPerRow = 4)
{
   if(!_ScalperMgmtEnabled() || MQLInfoInteger(MQL_TESTER) == 0)
      return(0);
   _EnsureScalperMgmtLevelCountsSize();
   int perRow = MathMax(1, itemsPerRow);
   int totalLevels = ArraySize(g_scalperMgmtLevelCounts);
   return((totalLevels + perRow - 1) / perRow);
}

void _UpdateScalperMgmtExtremes(int displayLevel, double lots)
{
   if(displayLevel > g_scalperMgmtHighestLevelReached)
      g_scalperMgmtHighestLevelReached = displayLevel;
   if(lots > g_scalperMgmtHighestLotsReached)
      g_scalperMgmtHighestLotsReached = lots;
}

string _ScalperMgmtExtremesText()
{
   if(!_ScalperMgmtEnabled())
      return("SG topo: nivel 0 | lote 0.00");
   return("SG topo: nivel " + IntegerToString(g_scalperMgmtHighestLevelReached) +
          " | lote " + DoubleToString(g_scalperMgmtHighestLotsReached, 2));
}

void _AdvanceScalperMgmtLevelState(string resultValue)
{
   if(!_ScalperMgmtEnabled())
      return;

   string resultNorm = _ToLower(_Trim(resultValue));
   if(resultNorm == "win")
   {
      if(_ScalperMgmtUsesSingleHandRecovery() || g_scalperMgmtHand >= 2)
         _ResetScalperMgmtCycle();
      else
         g_scalperMgmtHand = 2;
      return;
   }

   if(resultNorm == "loss")
   {
      g_scalperMgmtCycleHadLoss = true;
      if(g_scalperMgmtLevel < _ScalperMgmtMaxLevels())
      {
         g_scalperMgmtLevel++;
         g_scalperMgmtHand = 1;
      }
      else
         _ResetScalperMgmtCycle();
   }
}

bool _ShouldWriteBacktestReport()
{
   return(MQLInfoInteger(MQL_TESTER) != 0 && InpSaveBacktestReportTxt);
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
   string resultNorm = _ToLower(_Trim(resultValue));
   if(resultNorm != "win" && resultNorm != "loss" && resultNorm != "draw") return;
   if(resultTs <= 0) return;
   MqlDateTime resultParts;
   TimeToStruct(resultTs, resultParts);

   if(g_backtestFirstResultTs <= 0 || resultTs < g_backtestFirstResultTs)
      g_backtestFirstResultTs = resultTs;
   if(resultTs > g_backtestLastResultTs)
      g_backtestLastResultTs = resultTs;

   string dateKey = TimeToString(resultTs, TIME_DATE);
   string yearKey = IntegerToString(resultParts.year);
   _BacktestAccumulateBucket(g_backtestDateKeys, g_backtestDateWins, g_backtestDateLosses, g_backtestDateDraws, dateKey, resultNorm);
   _BacktestAccumulateBucket(g_backtestYearKeys, g_backtestYearWins, g_backtestYearLosses, g_backtestYearDraws, yearKey, resultNorm);
   _WriteBacktestReportTxt();
}

void _BacktestRegisterScalperResult(string resultValue, datetime resultTs)
{
   if(!_ShouldWriteBacktestReport()) return;
   string resultNorm = _ToLower(_Trim(resultValue));
   if(resultNorm != "win" && resultNorm != "loss" && resultNorm != "draw") return;
   if(resultTs <= 0) return;

   string dateKey = TimeToString(resultTs, TIME_DATE);
   MqlDateTime resultParts;
   TimeToStruct(resultTs, resultParts);
   string yearKey = IntegerToString(resultParts.year);

   _BacktestAccumulateBucket(g_scalperBacktestDateKeys, g_scalperBacktestDateWins, g_scalperBacktestDateLosses, g_scalperBacktestDateDraws, dateKey, resultNorm);
   _BacktestAccumulateBucket(g_scalperBacktestYearKeys, g_scalperBacktestYearWins, g_scalperBacktestYearLosses, g_scalperBacktestYearDraws, yearKey, resultNorm);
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
   return("bb_backtest_report_mt5_" + sym + "_" + tf + "_" + started + ".txt");
}

void _WriteBacktestReportTxt()
{
   if(!_ShouldWriteBacktestReport()) return;

   string fileName = _BacktestReportFileName();
   int handle = FileOpen(fileName, FILE_WRITE | FILE_TXT | FILE_ANSI | FILE_COMMON);
   if(handle == INVALID_HANDLE)
   {
      Print("Backtest relatorio MT5: falha ao abrir arquivo ", fileName, " erro=", IntegerToString(GetLastError()));
      return;
   }

   string firstDate = (g_backtestFirstResultTs > 0 ? TimeToString(g_backtestFirstResultTs, TIME_DATE) : "-");
   string lastDate = (g_backtestLastResultTs > 0 ? TimeToString(g_backtestLastResultTs, TIME_DATE) : "-");
   FileWrite(handle, "RELATORIO DE BACKTEST - BOLLINGER CANDLES BRIDGE MT5");
   FileWrite(handle, "Ativo: " + _Symbol);
   FileWrite(handle, "Timeframe: " + _GetTimeframeString());
   FileWrite(handle, "Fonte: " + _ResolveSignalFonte(""));
   FileWrite(handle, "Modo do sinal: " + _SignalModeName(g_signalModeCurrent));
   FileWrite(handle, "Inverter sinal base: " + string(g_invertSignalDirection ? "ON" : "OFF"));
   FileWrite(handle, "Skip loss: " + string(g_skipUntilLossEnabled ? "PULAR 1 LOSS" : "DESATIVADO"));
   FileWrite(handle, "Inverter direcao TP/SL: " + string(InpScalperInvertDirection ? "ON" : "OFF"));
   FileWrite(handle, "Sinal contrario com ordem aberta: " + _ScalperOppositeSignalModeText());
   FileWrite(handle, "Periodo analisado: " + firstDate + " ate " + lastDate);
   FileWrite(handle, "");
   FileWrite(handle, "RESUMO SINAL BASE");
   FileWrite(handle, "Wins: " + IntegerToString(g_scoreWins));
   FileWrite(handle, "Losses: " + IntegerToString(g_scoreLosses));
   FileWrite(handle, "Draws: " + IntegerToString(g_scoreDraws));
   FileWrite(handle, "Sinais: " + IntegerToString(g_scoreSignals));
   FileWrite(handle, "Assertividade: " + _HitRateText(g_scoreWins, g_scoreLosses));
   FileWrite(handle, "");
   FileWrite(handle, "POR ANO - SINAL BASE");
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
   FileWrite(handle, "POR DATA - SINAL BASE");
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
   FileWrite(handle, "");
   FileWrite(handle, "RESUMO OPERACIONAL TP/SL");
   FileWrite(handle, "Wins: " + IntegerToString(g_scalperScoreWins));
   FileWrite(handle, "Losses: " + IntegerToString(g_scalperScoreLosses));
   FileWrite(handle, "Draws: " + IntegerToString(g_scalperScoreDraws));
   FileWrite(handle, "Operacoes fechadas: " + IntegerToString(g_scalperScoreSignals));
   FileWrite(handle, "Max loss seq.: " + IntegerToString(g_scalperMaxLossStreak));
   FileWrite(handle, "Gestao Soros/Gale: " + string(InpEnableScalperSorosGale ? "ON" : "OFF"));
   FileWrite(handle, "Recuperacao SG em uma mao: " + string(InpScalperSorosGaleSingleHandRecovery ? "ON" : "OFF"));
   FileWrite(handle, "WhatsApp Soros/Gale: " + string(InpEnableWhatsappNotify ? "ON" : "OFF"));
   if(InpEnableWhatsappNotify)
   {
      FileWrite(handle, "WhatsApp numeros: " + InpWhatsappNumbers);
      FileWrite(handle, "WhatsApp abertura: " + string(InpWhatsappNotifyOnOpen ? "ON" : "OFF"));
      FileWrite(handle, "WhatsApp fechamento: " + string(InpWhatsappNotifyOnClose ? "ON" : "OFF"));
      FileWrite(handle, "WhatsApp avanco SG: " + string(InpWhatsappNotifyOnMgmtChange ? "ON" : "OFF"));
   }
   FileWrite(handle, "Nivel atual SG: " + IntegerToString(g_scalperMgmtLevel) + " | Mao atual SG: " + IntegerToString(g_scalperMgmtHand));
   FileWrite(handle, "Proximo lote SG: " + DoubleToString(g_scalperMgmtNextLots, 2));
   FileWrite(handle, "Maior nivel SG: " + IntegerToString(g_scalperMgmtHighestLevelReached));
   FileWrite(handle, "Maior lote SG: " + DoubleToString(g_scalperMgmtHighestLotsReached, 2));
   if(InpEnableScalperSorosGale)
   {
      _EnsureScalperMgmtLevelCountsSize();
      FileWrite(handle, "OCORRENCIAS POR NIVEL SG");
      for(int level = 0; level < ArraySize(g_scalperMgmtLevelCounts); level++)
         FileWrite(handle, "Nivel " + IntegerToString(level) + ": " + IntegerToString(g_scalperMgmtLevelCounts[level]) + " vezes");
   }
   FileWrite(handle, "Assertividade: " + _HitRateText(g_scalperScoreWins, g_scalperScoreLosses));
   FileWrite(handle, "");
   FileWrite(handle, "POR ANO - OPERACIONAL TP/SL");
   FileWrite(handle, "Ano | Ativo | Wins | Losses | Draws | Sinais | Hit");
   for(int sy = 0; sy < ArraySize(g_scalperBacktestYearKeys); sy++)
   {
      int yearSignalsScalper = g_scalperBacktestYearWins[sy] + g_scalperBacktestYearLosses[sy] + g_scalperBacktestYearDraws[sy];
      FileWrite(
         handle,
         g_scalperBacktestYearKeys[sy] +
         " | " + _Symbol +
         " | " + IntegerToString(g_scalperBacktestYearWins[sy]) +
         " | " + IntegerToString(g_scalperBacktestYearLosses[sy]) +
         " | " + IntegerToString(g_scalperBacktestYearDraws[sy]) +
         " | " + IntegerToString(yearSignalsScalper) +
         " | " + _HitRateText(g_scalperBacktestYearWins[sy], g_scalperBacktestYearLosses[sy])
      );
   }
   FileWrite(handle, "");
   FileWrite(handle, "POR DATA - OPERACIONAL TP/SL");
   FileWrite(handle, "Data | Ativo | Wins | Losses | Draws | Sinais | Hit");
   for(int sd = 0; sd < ArraySize(g_scalperBacktestDateKeys); sd++)
   {
      int daySignalsScalper = g_scalperBacktestDateWins[sd] + g_scalperBacktestDateLosses[sd] + g_scalperBacktestDateDraws[sd];
      FileWrite(
         handle,
         g_scalperBacktestDateKeys[sd] +
         " | " + _Symbol +
         " | " + IntegerToString(g_scalperBacktestDateWins[sd]) +
         " | " + IntegerToString(g_scalperBacktestDateLosses[sd]) +
         " | " + IntegerToString(g_scalperBacktestDateDraws[sd]) +
         " | " + IntegerToString(daySignalsScalper) +
         " | " + _HitRateText(g_scalperBacktestDateWins[sd], g_scalperBacktestDateLosses[sd])
      );
   }
   FileClose(handle);
   Print("Backtest relatorio MT5 salvo em Common\\Files: ", fileName,
         " | base=", TerminalInfoString(TERMINAL_COMMONDATA_PATH));
}

int _PatternScoreIndex(string pattern)
{
   string p = _ToLower(_Trim(pattern));
   if(p == "bullish_engulfing") return(0);
   if(p == "bearish_engulfing") return(1);
   if(p == "hammer") return(2);
   if(p == "shooting_star") return(3);
   if(p == "doji") return(4);
   if(p == "piercing_line") return(5);
   if(p == "dark_cloud_cover") return(6);
   if(p == "morning_star") return(7);
   if(p == "evening_star") return(8);
   if(p == "rsi") return(9);
   if(p == "harami_alta") return(10);
   if(p == "harami_baixa") return(11);
   return(-1);
}

string _PatternScoreLabel(int patternIndex)
{
   if(patternIndex == 0) return("Engolfo alta");
   if(patternIndex == 1) return("Engolfo baixa");
   if(patternIndex == 2) return("Martelo");
   if(patternIndex == 3) return("Estrela cadente");
   if(patternIndex == 4) return("Doji");
   if(patternIndex == 5) return("Linha perfurante");
   if(patternIndex == 6) return("Nuvem negra");
   if(patternIndex == 7) return("Estrela da manha");
   if(patternIndex == 8) return("Estrela da noite");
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

   string resultNorm = _ToLower(_Trim(resultValue));
   if(resultNorm != "win" && resultNorm != "loss" && resultNorm != "draw") return;

   g_patternSignals[patternIndex]++;
   if(resultNorm == "win") g_patternWins[patternIndex]++;
   else if(resultNorm == "loss") g_patternLosses[patternIndex]++;
   else g_patternDraws[patternIndex]++;
}

void _ApplyResultToLocalScores(string resultValue, string pattern, datetime resultTs = 0)
{
   string resultNorm = _ToLower(_Trim(resultValue));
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
   string resultNorm = _ToLower(_Trim(resultValue));
   if(!g_invertSignalDirection) return(resultNorm);
   if(resultNorm == "win") return("loss");
   if(resultNorm == "loss") return("win");
   return(resultNorm);
}

void _ApplyHistoricalResultToLocalScores(string resultValue, string pattern, datetime resultTs = 0)
{
   _ApplyResultToLocalScores(_ApplyInversionToResult(resultValue), pattern, resultTs);
}

void _RegisterScalperSignal()
{
}

void _AccumulateScalperScore(string resultNorm, datetime resultTs = 0)
{
   g_scalperScoreSignals++;
   if(resultNorm == "win") g_scalperScoreWins++;
   else if(resultNorm == "loss") g_scalperScoreLosses++;
   else g_scalperScoreDraws++;

   if(resultNorm == "loss")
   {
      g_scalperCurrentLossStreak++;
      if(g_scalperCurrentLossStreak > g_scalperMaxLossStreak)
         g_scalperMaxLossStreak = g_scalperCurrentLossStreak;
   }
   else
      g_scalperCurrentLossStreak = 0;

   _BacktestRegisterScalperResult(resultNorm, resultTs);
}

void _ApplyResultToScalperScores(string resultValue, datetime resultTs = 0)
{
   string resultNorm = _ToLower(_Trim(resultValue));
   if(resultNorm != "win" && resultNorm != "loss" && resultNorm != "draw") return;
   _AccumulateScalperScore(resultNorm, resultTs);
   _WriteBacktestReportTxt();
}

bool _HasTrackedScalperTpPosition(ulong positionId)
{
   if(positionId == 0) return(false);
   int count = ArraySize(g_scalperTpPositionIds);
   for(int i = 0; i < count; i++)
   {
      if(g_scalperTpPositionIds[i] == positionId)
         return(true);
   }
   return(false);
}

void _TrackScalperTpPosition(ulong positionId)
{
   if(positionId == 0 || _HasTrackedScalperTpPosition(positionId))
      return;
   int count = ArraySize(g_scalperTpPositionIds);
   ArrayResize(g_scalperTpPositionIds, count + 1);
   g_scalperTpPositionIds[count] = positionId;
}

bool _ConsumeTrackedScalperTpPosition(ulong positionId)
{
   if(positionId == 0) return(false);
   int count = ArraySize(g_scalperTpPositionIds);
   for(int i = 0; i < count; i++)
   {
      if(g_scalperTpPositionIds[i] != positionId)
         continue;
      for(int j = i; j < count - 1; j++)
         g_scalperTpPositionIds[j] = g_scalperTpPositionIds[j + 1];
      ArrayResize(g_scalperTpPositionIds, count - 1);
      return(true);
   }
   return(false);
}

void _RegisterScalperMgmtTrackedPosition(ulong positionId)
{
   if(positionId == 0)
   {
      _ClearScalperMgmtPendingEntry();
      return;
   }
   if(!_ScalperMgmtEnabled() || !g_scalperMgmtPendingEntry)
      return;

   int count = ArraySize(g_scalperMgmtPositionIds);
   ArrayResize(g_scalperMgmtPositionIds, count + 1);
   ArrayResize(g_scalperMgmtPositionStakeMoney, count + 1);
   ArrayResize(g_scalperMgmtPositionProfitMoney, count + 1);
   ArrayResize(g_scalperMgmtPositionLots, count + 1);
   ArrayResize(g_scalperMgmtPositionLevels, count + 1);
   ArrayResize(g_scalperMgmtPositionHands, count + 1);

   g_scalperMgmtPositionIds[count] = positionId;
   g_scalperMgmtPositionStakeMoney[count] = g_scalperMgmtPendingStakeMoney;
   g_scalperMgmtPositionProfitMoney[count] = g_scalperMgmtPendingProfitMoney;
   g_scalperMgmtPositionLots[count] = g_scalperMgmtPendingLots;
   g_scalperMgmtPositionLevels[count] = g_scalperMgmtPendingLevel;
   g_scalperMgmtPositionHands[count] = g_scalperMgmtPendingHand;
   _ClearScalperMgmtPendingEntry();
}

bool _ConsumeScalperMgmtTrackedPosition(ulong positionId,
                                        double &stakeMoney,
                                        double &profitMoney,
                                        double &lots,
                                        int &level,
                                        int &hand)
{
   stakeMoney = 0.0;
   profitMoney = 0.0;
   lots = 0.0;
   level = 1;
   hand = 1;
   if(positionId == 0)
      return(false);

   int count = ArraySize(g_scalperMgmtPositionIds);
   for(int i = 0; i < count; i++)
   {
      if(g_scalperMgmtPositionIds[i] != positionId)
         continue;

      stakeMoney = g_scalperMgmtPositionStakeMoney[i];
      profitMoney = g_scalperMgmtPositionProfitMoney[i];
      lots = g_scalperMgmtPositionLots[i];
      level = g_scalperMgmtPositionLevels[i];
      hand = g_scalperMgmtPositionHands[i];

      for(int j = i; j < count - 1; j++)
      {
         g_scalperMgmtPositionIds[j] = g_scalperMgmtPositionIds[j + 1];
         g_scalperMgmtPositionStakeMoney[j] = g_scalperMgmtPositionStakeMoney[j + 1];
         g_scalperMgmtPositionProfitMoney[j] = g_scalperMgmtPositionProfitMoney[j + 1];
         g_scalperMgmtPositionLots[j] = g_scalperMgmtPositionLots[j + 1];
         g_scalperMgmtPositionLevels[j] = g_scalperMgmtPositionLevels[j + 1];
         g_scalperMgmtPositionHands[j] = g_scalperMgmtPositionHands[j + 1];
      }

      ArrayResize(g_scalperMgmtPositionIds, count - 1);
      ArrayResize(g_scalperMgmtPositionStakeMoney, count - 1);
      ArrayResize(g_scalperMgmtPositionProfitMoney, count - 1);
      ArrayResize(g_scalperMgmtPositionLots, count - 1);
      ArrayResize(g_scalperMgmtPositionLevels, count - 1);
      ArrayResize(g_scalperMgmtPositionHands, count - 1);
      return(true);
   }
   return(false);
}

void _ResetScalperScoreBuckets()
{
   ArrayResize(g_scalperBacktestDateKeys, 0);
   ArrayResize(g_scalperBacktestDateWins, 0);
   ArrayResize(g_scalperBacktestDateLosses, 0);
   ArrayResize(g_scalperBacktestDateDraws, 0);
   ArrayResize(g_scalperBacktestYearKeys, 0);
   ArrayResize(g_scalperBacktestYearWins, 0);
   ArrayResize(g_scalperBacktestYearLosses, 0);
   ArrayResize(g_scalperBacktestYearDraws, 0);
   ArrayResize(g_scalperMgmtLevelCounts, 0);
   g_scalperScoreWins = 0;
   g_scalperScoreLosses = 0;
   g_scalperScoreDraws = 0;
   g_scalperScoreSignals = 0;
   g_scalperCurrentLossStreak = 0;
   g_scalperMaxLossStreak = 0;
   _ResetScalperMgmtCycle();
}

bool _HasHistoryTrackedScalperTpPosition(ulong &positionIds[], ulong positionId)
{
   if(positionId == 0) return(false);
   int count = ArraySize(positionIds);
   for(int i = 0; i < count; i++)
   {
      if(positionIds[i] == positionId)
         return(true);
   }
   return(false);
}

void _TrackHistoryScalperTpPosition(ulong &positionIds[], ulong positionId)
{
   if(positionId == 0 || _HasHistoryTrackedScalperTpPosition(positionIds, positionId))
      return;
   int count = ArraySize(positionIds);
   ArrayResize(positionIds, count + 1);
   positionIds[count] = positionId;
}

void _RebuildScalperScoresFromHistory()
{
   if(!_ShouldWriteBacktestReport()) return;

   datetime historyTo = TimeCurrent();
   if(historyTo <= 0)
      historyTo = D'2100.01.01 00:00';
   if(!HistorySelect(0, historyTo))
      return;

   _ResetScalperScoreBuckets();

   ulong trackedTpPositionIds[];
   int deals = HistoryDealsTotal();
   for(int i = 0; i < deals; i++)
   {
      ulong dealTicket = HistoryDealGetTicket(i);
      if(dealTicket == 0)
         continue;

      if(HistoryDealGetString(dealTicket, DEAL_SYMBOL) != _Symbol)
         continue;

      long magic = HistoryDealGetInteger(dealTicket, DEAL_MAGIC);
      if(magic != BB_SCALPER_MAGIC)
         continue;

      ENUM_DEAL_ENTRY entry = (ENUM_DEAL_ENTRY)HistoryDealGetInteger(dealTicket, DEAL_ENTRY);
      ulong positionId = (ulong)HistoryDealGetInteger(dealTicket, DEAL_POSITION_ID);
      string comment = HistoryDealGetString(dealTicket, DEAL_COMMENT);

      if(entry == DEAL_ENTRY_IN)
      {
         if(StringFind(comment, "BB Scalper TP") >= 0)
            _TrackHistoryScalperTpPosition(trackedTpPositionIds, positionId);
         continue;
      }

      if(entry != DEAL_ENTRY_OUT && entry != DEAL_ENTRY_OUT_BY)
         continue;
      if(!_HasHistoryTrackedScalperTpPosition(trackedTpPositionIds, positionId))
         continue;

      ENUM_DEAL_REASON reason = (ENUM_DEAL_REASON)HistoryDealGetInteger(dealTicket, DEAL_REASON);
      double profit = HistoryDealGetDouble(dealTicket, DEAL_PROFIT) +
                      HistoryDealGetDouble(dealTicket, DEAL_SWAP) +
                      HistoryDealGetDouble(dealTicket, DEAL_COMMISSION);
      string resultValue = "draw";
      if(reason == DEAL_REASON_TP)
         resultValue = "win";
      else if(reason == DEAL_REASON_SL)
         resultValue = "loss";
      else if(profit > 0.0)
         resultValue = "win";
      else if(profit < 0.0)
         resultValue = "loss";

      datetime dealTs = (datetime)HistoryDealGetInteger(dealTicket, DEAL_TIME);
      _AccumulateScalperScore(resultValue, dealTs);
      if(_ScalperMgmtEnabled())
      {
         _UpdateScalperMgmtExtremes(MathMax(0, g_scalperMgmtLevel - 1), HistoryDealGetDouble(dealTicket, DEAL_VOLUME));
         _RegisterScalperMgmtLevelCount(MathMax(0, g_scalperMgmtLevel - 1));
         _AdvanceScalperMgmtLevelState(resultValue);
      }
   }
}

string _ResolveSameBarScalperHit(bool isCall, double barOpen, double barClose, double tpPrice, double slPrice)
{
   double distTp = MathAbs(tpPrice - barOpen);
   double distSl = MathAbs(barOpen - slPrice);
   if(distTp + 0.0000001 < distSl)
      return("win");
   if(distSl + 0.0000001 < distTp)
      return("loss");
   if(barClose >= barOpen)
      return(isCall ? "loss" : "win");
   return(isCall ? "win" : "loss");
}

bool _ResolveHistoricalScalperResult(string direction, int signalShift, string &resultValue)
{
   resultValue = "";
   string dir = _ResolveScalperTradeDirection(direction);
   if(dir == "unknown") return(false);
   int entryShift = signalShift - 1;
   if(entryShift < 0 || entryShift >= g_Bars) return(false);

   double entryPrice = Open[entryShift];
   if(entryPrice <= 0.0) return(false);

   double pointValue = _ScalperPointValue();
   int tpPoints = 0;
   int slPoints = 0;
   bool atrTpApplied = false;
   bool atrSlApplied = false;
   _ResolveScalperRiskPoints(entryShift, 0, tpPoints, slPoints, atrTpApplied, atrSlApplied);
   double tpPrice = 0.0;
   double slPrice = 0.0;
   bool isCall = (dir == "call");
   if(isCall)
   {
      tpPrice = entryPrice + (tpPoints * pointValue);
      slPrice = entryPrice - (slPoints * pointValue);
   }
   else
   {
      tpPrice = entryPrice - (tpPoints * pointValue);
      slPrice = entryPrice + (slPoints * pointValue);
   }

   for(int shift = entryShift; shift >= 0; shift--)
   {
      bool hitTp = (isCall ? (High[shift] >= tpPrice) : (Low[shift] <= tpPrice));
      bool hitSl = (isCall ? (Low[shift] <= slPrice) : (High[shift] >= slPrice));
      if(!hitTp && !hitSl)
         continue;
      if(hitTp && !hitSl)
      {
         resultValue = "win";
         return(true);
      }
      if(hitSl && !hitTp)
      {
         resultValue = "loss";
         return(true);
      }

      resultValue = _ResolveSameBarScalperHit(isCall, Open[shift], Close[shift], tpPrice, slPrice);
      return(true);
   }
   return(false);
}

string _ScoreLine1(int wins, int losses)
{
   return("Wins: " + IntegerToString(wins) + "   Losses: " + IntegerToString(losses));
}

string _ScoreLine2(int draws, int signals)
{
   return("Draws: " + IntegerToString(draws) + "   Sinais: " + IntegerToString(signals));
}

string _ScalperRiskModeText(bool useAtr, double atrMultiplier, int fixedPoints)
{
   if(useAtr && atrMultiplier > 0.0)
      return("ATRx" + DoubleToString(atrMultiplier, 2));
   return(IntegerToString(MathMax(1, fixedPoints)));
}

string _ScalperLotModeText()
{
   if(InpScalperAutoLotByMoney)
      return("Auto SL $" + DoubleToString(MathMax(0.0, InpScalperStopLossUsd), 2));
   return("Fixo " + DoubleToString(MathMax(0.0, InpScalperLots), 2));
}

bool _ScalperMgmtEnabled()
{
   return(InpEnableScalperMode && InpEnableScalperSorosGale);
}

int _ScalperMgmtMaxLevels()
{
   return(MathMax(1, InpScalperSorosGaleLevels));
}

bool _ScalperMgmtUsesSingleHandRecovery()
{
   return(InpScalperSorosGaleSingleHandRecovery);
}

double _ScalperMgmtNextRecoveryRiskMoney(double totalFailedRisk)
{
   if(_ScalperMgmtUsesSingleHandRecovery())
      return(totalFailedRisk);
   return(totalFailedRisk / 2.0);
}

void _ResetScalperMgmtCycle()
{
   g_scalperMgmtLevel = 1;
   g_scalperMgmtHand = 1;
   g_scalperMgmtCycleHadLoss = false;
   g_scalperMgmtLossSumMoney = 0.0;
   g_scalperMgmtNextRiskMoney = 0.0;
   g_scalperMgmtNextLots = 0.0;
   ArrayResize(g_scalperMgmtLevelSessionPnL, 0);
}

void _ClearScalperMgmtPendingEntry()
{
   g_scalperMgmtPendingEntry = false;
   g_scalperMgmtPendingStakeMoney = 0.0;
   g_scalperMgmtPendingProfitMoney = 0.0;
   g_scalperMgmtPendingLots = 0.0;
   g_scalperMgmtPendingLevel = 1;
   g_scalperMgmtPendingHand = 1;
}

void _SetScalperMgmtPendingEntry(double stakeMoney,
                                 double profitMoney,
                                 double lots,
                                 int level,
                                 int hand)
{
   g_scalperMgmtPendingEntry = true;
   g_scalperMgmtPendingStakeMoney = MathMax(0.0, stakeMoney);
   g_scalperMgmtPendingProfitMoney = MathMax(0.0, profitMoney);
   g_scalperMgmtPendingLots = MathMax(0.0, lots);
   g_scalperMgmtPendingLevel = MathMax(1, level);
   g_scalperMgmtPendingHand = MathMax(1, hand);
   _UpdateScalperMgmtExtremes(MathMax(0, level - 1), lots);
}

void _UpdateScalperMgmtNextLotPreview(double referenceLots, double referenceStakeMoney)
{
   g_scalperMgmtNextLots = 0.0;
   if(g_scalperMgmtNextRiskMoney <= 0.0 || referenceLots <= 0.0 || referenceStakeMoney <= 0.0)
      return;
   double previewLots = referenceLots * (g_scalperMgmtNextRiskMoney / referenceStakeMoney);
   g_scalperMgmtNextLots = _NormalizeScalperLots(previewLots);
}

void _AdvanceScalperMgmtFromClosedTrade(string resultValue,
                                        double stakeMoney,
                                        double profitMoney,
                                        double closedLots)
{
   if(!_ScalperMgmtEnabled())
   {
      _ResetScalperMgmtCycle();
      return;
   }

   stakeMoney = MathMax(0.0, stakeMoney);
   profitMoney = MathMax(0.0, profitMoney);
   closedLots = MathMax(0.0, closedLots);
   string resultNorm = _ToLower(_Trim(resultValue));

   if(stakeMoney <= 0.0)
   {
      _ResetScalperMgmtCycle();
      return;
   }

   if(resultNorm == "win")
   {
      if(_ScalperMgmtUsesSingleHandRecovery() || g_scalperMgmtHand >= 2)
      {
         _ResetScalperMgmtCycle();
      }
      else
      {
         g_scalperMgmtNextRiskMoney = stakeMoney + profitMoney;
         g_scalperMgmtHand = 2;
         _UpdateScalperMgmtNextLotPreview(closedLots, stakeMoney);
      }
      return;
   }

   if(resultNorm == "loss")
   {
      g_scalperMgmtCycleHadLoss = true;
      double levelBaseStake = stakeMoney;
      if(!_ScalperMgmtUsesSingleHandRecovery() && g_scalperMgmtHand >= 2 && profitMoney > 0.0)
      {
         double divisor = 1.0 + (profitMoney / stakeMoney);
         if(divisor < 0.01)
            divisor = 0.01;
         levelBaseStake = stakeMoney / divisor;
      }
      double totalFailedRisk = g_scalperMgmtLossSumMoney + levelBaseStake;
      g_scalperMgmtLossSumMoney = totalFailedRisk;
      if(g_scalperMgmtLevel < _ScalperMgmtMaxLevels())
      {
         g_scalperMgmtLevel++;
         g_scalperMgmtHand = 1;
         g_scalperMgmtNextRiskMoney = _ScalperMgmtNextRecoveryRiskMoney(totalFailedRisk);
         _UpdateScalperMgmtNextLotPreview(closedLots, stakeMoney);
      }
      else
         _ResetScalperMgmtCycle();
      return;
   }

   g_scalperMgmtNextRiskMoney = stakeMoney;
   _UpdateScalperMgmtNextLotPreview(closedLots, stakeMoney);
}

string _ScalperMgmtStatusText()
{
   if(!_ScalperMgmtEnabled())
      return("Gestao SG: OFF");

   string nextLotText = (g_scalperMgmtNextLots > 0.0 ? DoubleToString(g_scalperMgmtNextLots, 2) : "base");
   string lossText = (g_scalperMgmtCycleHadLoss ? " | recuperacao" : "");
   string handModeText = (_ScalperMgmtUsesSingleHandRecovery() ? " | 1 mao/nivel" : "");
   return("Gestao SG: ON | Nivel " + IntegerToString(g_scalperMgmtLevel) +
          " | Mao " + IntegerToString(g_scalperMgmtHand) +
          " | Prox lote " + nextLotText +
          lossText +
          handModeText);
}

double _ScalperUsdToAccountMoney(double usdAmount)
{
   double value = MathMax(0.0, usdAmount);
   string accountCurrency = _ToUpper(AccountInfoString(ACCOUNT_CURRENCY));
   if(accountCurrency == "USC" || accountCurrency == "USCENT" || accountCurrency == "CENT")
      return(value * 100.0);
   return(value);
}

double _ScalperMoneyPerPointPerLot(bool forProfit)
{
   double tickSize = 0.0;
   if(!SymbolInfoDouble(_Symbol, SYMBOL_TRADE_TICK_SIZE, tickSize) || tickSize <= 0.0)
      return(0.0);

   double tickValue = 0.0;
   if(forProfit)
      SymbolInfoDouble(_Symbol, SYMBOL_TRADE_TICK_VALUE_PROFIT, tickValue);
   else
      SymbolInfoDouble(_Symbol, SYMBOL_TRADE_TICK_VALUE_LOSS, tickValue);
   if(tickValue <= 0.0)
      SymbolInfoDouble(_Symbol, SYMBOL_TRADE_TICK_VALUE, tickValue);
   if(tickValue <= 0.0)
      return(0.0);

   double pointValue = _ScalperPointValue();
   if(pointValue <= 0.0)
      return(0.0);

   return((pointValue / tickSize) * tickValue);
}

bool _ResolveScalperAutoLots(int tpPoints,
                             int slPoints,
                             double &volume,
                             string &lotMode,
                             double &expectedTpMoney,
                             double &expectedSlMoney)
{
   volume = _NormalizeScalperLots(InpScalperLots);
   lotMode = "fixo";
   expectedTpMoney = 0.0;
   expectedSlMoney = 0.0;
   double baseVolume = volume;

   double profitPerPointLot = _ScalperMoneyPerPointPerLot(true);
   double lossPerPointLot = _ScalperMoneyPerPointPerLot(false);
   if(tpPoints > 0 && profitPerPointLot > 0.0 && volume > 0.0)
      expectedTpMoney = tpPoints * profitPerPointLot * volume;
   if(slPoints > 0 && lossPerPointLot > 0.0 && volume > 0.0)
      expectedSlMoney = slPoints * lossPerPointLot * volume;

   if(InpScalperAutoLotByMoney)
   {
      double targetLossMoney = _ScalperUsdToAccountMoney(InpScalperStopLossUsd);
      if(targetLossMoney > 0.0 && slPoints > 0 && lossPerPointLot > 0.0)
      {
         double requestedLots = targetLossMoney / (slPoints * lossPerPointLot);
         if(requestedLots > 0.0)
         {
            double autoLots = _NormalizeScalperLots(requestedLots);
            if(autoLots > 0.0)
            {
               volume = autoLots;
               expectedTpMoney = (tpPoints > 0 ? (tpPoints * profitPerPointLot * volume) : 0.0);
               expectedSlMoney = (slPoints > 0 ? (slPoints * lossPerPointLot * volume) : 0.0);
               lotMode = "auto_sl_usd";
            }
         }
      }
   }

   double baseExpectedSlMoney = expectedSlMoney;

   if(!_ScalperMgmtEnabled())
   {
      if(InpEnableLog)
         Print("Scalper lot calc: sym=", _Symbol,
               " mode=", lotMode,
               " base_lot=", DoubleToString(baseVolume, 2),
               " final_lot=", DoubleToString(volume, 2),
               " sl_pts=", IntegerToString(slPoints),
               " tp_pts=", IntegerToString(tpPoints),
               " loss_per_point_lot=", DoubleToString(lossPerPointLot, 6),
               " profit_per_point_lot=", DoubleToString(profitPerPointLot, 6),
               " exp_sl_money=", DoubleToString(expectedSlMoney, 2),
               " exp_tp_money=", DoubleToString(expectedTpMoney, 2),
               " acct_ccy=", AccountInfoString(ACCOUNT_CURRENCY));
      return(true);
   }

   if(expectedSlMoney <= 0.0 || expectedTpMoney < 0.0)
      return(true);

   double targetRiskMoney = g_scalperMgmtNextRiskMoney;
   if(targetRiskMoney <= 0.0)
      targetRiskMoney = expectedSlMoney;
   if(targetRiskMoney <= 0.0)
      return(true);

   double lossMoneyPerLot = slPoints * lossPerPointLot;
   if(lossMoneyPerLot <= 0.0)
      return(true);

   double managedLots = _NormalizeScalperLots(targetRiskMoney / lossMoneyPerLot);
   if(managedLots <= 0.0)
      return(true);

   volume = managedLots;
   expectedTpMoney = (tpPoints > 0 ? (tpPoints * profitPerPointLot * volume) : 0.0);
   expectedSlMoney = (slPoints > 0 ? (slPoints * lossPerPointLot * volume) : 0.0);
   g_scalperMgmtNextLots = volume;
   lotMode += "+sg";
   if(InpEnableLog)
      Print("Scalper lot calc: sym=", _Symbol,
            " mode=", lotMode,
            " base_lot=", DoubleToString(baseVolume, 2),
            " auto_or_base_lot=", DoubleToString((baseExpectedSlMoney > 0.0 ? (baseExpectedSlMoney / MathMax(0.0000001, slPoints * lossPerPointLot)) : baseVolume), 2),
            " final_lot=", DoubleToString(volume, 2),
            " sg_level=", IntegerToString(g_scalperMgmtLevel),
            " sg_hand=", IntegerToString(g_scalperMgmtHand),
            " sg_target_risk=", DoubleToString(targetRiskMoney, 2),
            " sl_pts=", IntegerToString(slPoints),
            " tp_pts=", IntegerToString(tpPoints),
            " loss_per_point_lot=", DoubleToString(lossPerPointLot, 6),
            " profit_per_point_lot=", DoubleToString(profitPerPointLot, 6),
            " base_exp_sl_money=", DoubleToString(baseExpectedSlMoney, 2),
            " exp_sl_money=", DoubleToString(expectedSlMoney, 2),
            " exp_tp_money=", DoubleToString(expectedTpMoney, 2),
            " acct_ccy=", AccountInfoString(ACCOUNT_CURRENCY));
   return(true);
}

void _ResolveScalperRiskPoints(int atrShift,
                               int minStopPoints,
                               int &tpPoints,
                               int &slPoints,
                               bool &atrTpApplied,
                               bool &atrSlApplied)
{
   tpPoints = MathMax(MathMax(1, InpScalperTakeProfitPoints), minStopPoints);
   slPoints = MathMax(MathMax(1, InpScalperStopLossPoints), minStopPoints);
   atrTpApplied = false;
   atrSlApplied = false;

   if((!InpScalperUseAtrTakeProfit && !InpScalperUseAtrStopLoss) || atrShift < 0)
      return;

   double pointValue = _ScalperPointValue();
   if(pointValue <= 0.0)
      return;

   double atrValue = _iATRValue(_Symbol, _Period, MathMax(1, InpScalperAtrPeriod), atrShift);
   if(atrValue == EMPTY_VALUE || atrValue <= 0.0)
      return;

   if(InpScalperUseAtrTakeProfit && InpScalperAtrTakeProfitMultiplier > 0.0)
   {
      int atrTpPoints = (int)MathCeil((atrValue * InpScalperAtrTakeProfitMultiplier) / pointValue);
      if(atrTpPoints > 0)
      {
         tpPoints = MathMax(MathMax(1, atrTpPoints), minStopPoints);
         atrTpApplied = true;
      }
   }

   if(InpScalperUseAtrStopLoss && InpScalperAtrStopLossMultiplier > 0.0)
   {
      int atrSlPoints = (int)MathCeil((atrValue * InpScalperAtrStopLossMultiplier) / pointValue);
      if(atrSlPoints > 0)
      {
         slPoints = MathMax(MathMax(1, atrSlPoints), minStopPoints);
         atrSlApplied = true;
      }
   }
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
   return("BB_SCORE_" + IntegerToString((int)ChartID()));
}

string _GlobalScoreRevisionKey()
{
   return("BB_SCORE_CONFIG_REV_MT5");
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
      GlobalVariableSet(key, (double)revision);
   }
   return(revision);
}

void _BumpGlobalScoreRevision()
{
   int nextRevision = _CurrentGlobalScoreRevision() + 1;
   GlobalVariableSet(_GlobalScoreRevisionKey(), (double)nextRevision);
   _InvalidateGlobalScoreCache();
}

string _ChartScoreKey(string suffix)
{
   return(_ChartScorePrefix() + "_" + suffix);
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
   g_lastScoreHeartbeatMs = _NowMs();
   GlobalVariableSet(_ChartScoreKey("REV"), _CurrentGlobalScoreRevision());
   GlobalVariableSet(_ChartScoreKey("ACTIVE"), TimeCurrent() > 0 ? (double)TimeCurrent() : (double)GetTickCount());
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
   _InvalidateGlobalScoreCache();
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
   _InvalidateGlobalScoreCache();
}

void _GetGlobalScores(int &wins, int &losses, int &draws, int &signals)
{
   _UpdateGlobalScoreCache(false);
   wins = g_cachedGlobalWins;
   losses = g_cachedGlobalLosses;
   draws = g_cachedGlobalDraws;
   signals = g_cachedGlobalSignals;
}

void _GetGlobalPatternScores(int &wins[], int &losses[], int &draws[], int &signals[])
{
   _UpdateGlobalScoreCache(false);
   ArrayCopy(wins, g_cachedPatternWins);
   ArrayCopy(losses, g_cachedPatternLosses);
   ArrayCopy(draws, g_cachedPatternDraws);
   ArrayCopy(signals, g_cachedPatternSignals);
}

void _DrawSignalArrow(string direction, datetime barTime, double anchorPrice)
{
   if(!InpDrawSignalArrows || barTime <= 0 || anchorPrice <= 0.0) return;

   string dir = _NormalizeDirection(direction);
   string arrowName = "BB_SIG_" + IntegerToString((int)barTime) + "_" + dir;
   if(ObjectFind(0, arrowName) < 0)
      ObjectCreate(0, arrowName, OBJ_ARROW, 0, barTime, anchorPrice);

   double offset = MathMax(0, InpArrowOffsetPoints) * g_Point;
   double price = anchorPrice;
   int code = InpArrowCodeCall;
   color c = InpCallArrowColor;
   if(dir == "call")
      price = anchorPrice - offset;
   else
   {
      price = anchorPrice + offset;
      code = InpArrowCodePut;
      c = InpPutArrowColor;
   }

   ObjectMove(0, arrowName, 0, barTime, price);
   ObjectSetInteger(0, arrowName, OBJPROP_ARROWCODE, code);
   ObjectSetInteger(0, arrowName, OBJPROP_COLOR, c);
   ObjectSetInteger(0, arrowName, OBJPROP_WIDTH, 1);
   ObjectSetInteger(0, arrowName, OBJPROP_HIDDEN, false);
   ObjectSetInteger(0, arrowName, OBJPROP_SELECTABLE, false);
   ObjectSetInteger(0, arrowName, OBJPROP_SELECTED, false);
}

void _DrawPatternLabel(string direction, string pattern, datetime barTime, double anchorPrice)
{
   if(!InpDrawPatternLabels || barTime <= 0 || anchorPrice <= 0.0) return;

   string dir = _NormalizeDirection(direction);
   string pat = _PatternShortLabel(pattern);
   string labelName = "BB_PAT_" + IntegerToString((int)barTime) + "_" + dir;
   if(ObjectFind(0, labelName) < 0)
      ObjectCreate(0, labelName, OBJ_TEXT, 0, barTime, anchorPrice);

   double offset = MathMax(0, InpPatternLabelOffsetPoints) * g_Point;
   double price = (dir == "call" ? anchorPrice - offset : anchorPrice + offset);
   color c = _PatternColor(pattern, dir);

   ObjectMove(0, labelName, 0, barTime, price);
   ObjectSetString(0, labelName, OBJPROP_TEXT, pat);
   ObjectSetString(0, labelName, OBJPROP_FONT, "Arial");
   ObjectSetInteger(0, labelName, OBJPROP_FONTSIZE, 8);
   ObjectSetInteger(0, labelName, OBJPROP_COLOR, c);
   ObjectSetInteger(0, labelName, OBJPROP_HIDDEN, false);
   ObjectSetInteger(0, labelName, OBJPROP_SELECTABLE, false);
   ObjectSetInteger(0, labelName, OBJPROP_SELECTED, false);
}

void _DrawTouchMarker(bool isLowerBand, datetime barTime, double anchorPrice)
{
   if(!InpDrawTouchMarkers || barTime <= 0 || anchorPrice <= 0.0) return;

   string markerName = "BB_TOUCH_" + IntegerToString((int)barTime) + (isLowerBand ? "_LOWER" : "_UPPER");
   if(ObjectFind(0, markerName) < 0)
      ObjectCreate(0, markerName, OBJ_ARROW, 0, barTime, anchorPrice);

   double offset = MathMax(0, InpTouchMarkerOffsetPoints) * g_Point;
   double price = (isLowerBand ? anchorPrice - offset : anchorPrice + offset);
   ObjectMove(0, markerName, 0, barTime, price);
   ObjectSetInteger(0, markerName, OBJPROP_ARROWCODE, (isLowerBand ? InpTouchMarkerCodeLower : InpTouchMarkerCodeUpper));
   ObjectSetInteger(0, markerName, OBJPROP_COLOR, (isLowerBand ? InpTouchLowerColor : InpTouchUpperColor));
   ObjectSetInteger(0, markerName, OBJPROP_WIDTH, 1);
   ObjectSetInteger(0, markerName, OBJPROP_HIDDEN, false);
   ObjectSetInteger(0, markerName, OBJPROP_SELECTABLE, false);
   ObjectSetInteger(0, markerName, OBJPROP_SELECTED, false);
}

string _PatternShortLabel(string pattern)
{
   string p = _ToLower(_Trim(pattern));
   if(p == "rsi") return("RSI");
   if(p == "bullish_engulfing") return("ENG ALTA");
   if(p == "bearish_engulfing") return("ENG BAIXA");
   if(p == "harami_alta") return("HAR ALTA");
   if(p == "harami_baixa") return("HAR BAIXA");
   if(p == "hammer") return("MARTELO");
   if(p == "shooting_star") return("ESTRELA");
   if(p == "doji") return("DOJI");
   if(p == "piercing_line") return("PIERCING");
   if(p == "dark_cloud_cover") return("NUVEM");
   if(p == "morning_star") return("MANHA");
   if(p == "evening_star") return("NOITE");
   return(p);
}

color _PatternColor(string pattern, string direction)
{
   string p = _ToLower(_Trim(pattern));
   if(p == "rsi") return(clrWhite);
   if(p == "hammer") return(clrLimeGreen);
   if(p == "shooting_star") return(clrOrangeRed);
   if(p == "bullish_engulfing") return(clrDeepSkyBlue);
   if(p == "bearish_engulfing") return(clrMagenta);
   if(p == "harami_alta") return(clrMediumSpringGreen);
   if(p == "harami_baixa") return(clrTomato);
   if(p == "doji") return(clrGold);
   if(p == "piercing_line") return(clrTurquoise);
   if(p == "dark_cloud_cover") return(clrIndianRed);
   if(p == "morning_star") return(clrSpringGreen);
   if(p == "evening_star") return(clrSalmon);
   return(_NormalizeDirection(direction) == "call" ? InpCallArrowColor : InpPutArrowColor);
}

int _SignalCooldownSeconds()
{
   return(MathMax(0, InpMinMinutesBetweenSignals) * 60);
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
   if(InpEnableLog)
      Print("Cooldown: sinal ignorado no ativo. sym=", _Symbol,
            " dir=", direction,
            " pattern=", pattern,
            " atual=", TimeToString(checkTs, TIME_DATE|TIME_MINUTES),
            " ultimo=", TimeToString(lastTs, TIME_DATE|TIME_MINUTES),
            " min=", InpMinMinutesBetweenSignals);
   return(false);
}

void _RememberLiveSignalCooldown(datetime signalBarTime)
{
   datetime storeTs = (signalBarTime > 0 ? signalBarTime : TimeCurrent());
   if(storeTs <= 0) return;
   GlobalVariableSet(_SignalCooldownKey(), (double)storeTs);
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
      if(InpEnableLog)
         Print("Skip loss: sinal ignorado durante avaliacao pendente. sym=", _Symbol, " dir=", direction, " pattern=", pattern);
      return(true);
   }

   string dir = _NormalizeDirection(direction);
   if(!_CanEmitLiveSignal(signalBarTime, dir, pattern))
      return(true);
   string tf = _GetTimeframeString();
   string fonte = _ResolveSignalFonte("");
   datetime signalTs = TimeCurrent();
   string levelId = "bb_" + pattern;
   string signalKey = _BuildSignalKey(_Symbol, dir, tf, signalTs, levelId, -1, bandPrice);
   double entryPrice = _EntryPriceForDirection(dir);
   if(entryPrice <= 0.0) return(false);
   if(_BlockSignalByNewsIfNeeded(direction, pattern, Time[1]))
      return(true);

   int state = _GetSkipCycleState();
   bool sendNow = (state == BB_SKIP_SEND_NEXT);
   if(sendNow)
   {
      _TriggerSignal(direction, pattern, bandPrice, touchBarTime);
      if(!g_pendingActive) return(false);
      _StartSkipCyclePending(true, g_pendingIsCall, g_pendingEntryPrice, g_pendingEntryBarTime, g_pendingSignalTs, g_pendingSignalKey, g_pendingSignalTf, g_pendingFonte, g_pendingPattern);
      if(InpEnableLog)
         Print("Skip loss: sinal real liberado. sym=", _Symbol, " dir=", dir, " pattern=", pattern);
      return(true);
   }

   _StartSkipCyclePending(false, (dir == "call"), entryPrice, Time[0], signalTs, signalKey, tf, fonte, pattern);
   if(InpEnableLog)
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
   if(InpEnableLog)
      Print("Filtro cor proxima vela: aguardando confirmacao. sym=", _Symbol,
            " dir=", (g_nextCandleColorPendingIsCall ? "call" : "put"),
            " pattern=", pattern);
   _RefreshChartUi();
}

bool _IsCandleColorFavorable(bool isCall, int shift)
{
   if(shift < 0 || shift >= g_Bars) return(false);
   if(isCall)
      return(Close[shift] > Open[shift]);
   return(Close[shift] < Open[shift]);
}

bool _ProcessNextCandleColorPending()
{
   if(!g_nextCandleColorPendingActive) return(false);
   int shift = 1;
   if(shift >= g_Bars) return(false);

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
      if(InpEnableLog)
         Print("Filtro cor proxima vela: sinal descartado. sym=", _Symbol,
               " dir=", direction,
               " pattern=", pattern,
               " candle_open=", DoubleToString(Open[shift], _Digits),
               " candle_close=", DoubleToString(Close[shift], _Digits));
      return(false);
   }

   if(InpEnableLog)
      Print("Filtro cor proxima vela: confirmacao aprovada. sym=", _Symbol,
            " dir=", direction,
            " pattern=", pattern);

   if(g_skipUntilLossEnabled)
   {
      if(_HandleSkipCycleCandidate(direction, pattern, bandPrice, touchBarTime, Time[0]))
         return(true);
   }
   if(_ConsumeBlockedSignal(direction, pattern)) return(true);

   return(_TriggerSignalAdvanced(direction,
                                 pattern,
                                 bandPrice,
                                 touchBarTime,
                                 Time[0],
                                 (isCall ? Low[0] : High[0]),
                                 Time[0],
                                 true));
}

bool _TriggerSignalAdvanced(string direction,
                            string pattern,
                            double bandPrice,
                            datetime touchBarTime,
                            datetime signalBarTime,
                            double signalAnchorPrice,
                            datetime pendingEntryBarTime,
                            bool pendingUseEntryBarOpen)
{
   string tf = _GetTimeframeString();
   string dir = _ResolveOperationalDirection(direction);
   if(_BlockSignalByNewsIfNeeded(dir, pattern, signalBarTime))
      return(false);
   if(!_CanEmitLiveSignal(signalBarTime, dir, pattern))
      return(false);
   string fonte = _ResolveSignalFonte("");
   datetime signalTs = TimeCurrent();
   string levelId = "bb_" + pattern;
   string signalKey = _BuildSignalKey(_Symbol, dir, tf, signalTs, levelId, -1, bandPrice);
   bool ok = _SendCloudExecuteSignal(_Symbol, dir, tf, bandPrice, levelId, signalTs, signalKey, pattern, touchBarTime);
   bool allowTesterFallback = (InpEnableScalperMode && MQLInfoInteger(MQL_TESTER) != 0);
   if(!ok && !allowTesterFallback)
      return(false);
   if(!ok && allowTesterFallback && InpEnableLog)
      Print("Tester: envio HTTP falhou, mas o sinal seguira para abertura de ordem local. signal_key=", signalKey);
   if(InpEnableScalperMode)
   {
      _RegisterScalperSignal();
      _TryOpenScalperTrade(dir, signalKey, pattern);
   }

   _DrawSignalArrow(dir, signalBarTime, signalAnchorPrice);
   _DrawPatternLabel(dir, pattern, signalBarTime, signalAnchorPrice);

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

   if(InpEnableLog)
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
   if(g_skipUntilLossEnabled && g_skipPendingActive) return(false);
   if(g_Bars < MathMax(10, InpBollingerPeriod + 5)) return(false);

   int tfSeconds = _CurrentTfSeconds();
   int leadSeconds = MathMax(1, InpPreCloseLeadSeconds);
   datetime currentBarTime = Time[0];
   if(currentBarTime <= 0 || tfSeconds <= 0) return(false);
   if(g_lastTriggeredSignalBarTime == currentBarTime) return(false);

   int remaining = (int)((currentBarTime + tfSeconds) - TimeCurrent());
   if(remaining <= 0 || remaining > leadSeconds) return(false);

   double upperBand = _iBandsValue(_Symbol, _Period, InpBollingerPeriod, InpBollingerDeviation, InpBollingerShift, InpBollingerAppliedPrice, BB_BANDS_MODE_UPPER, 0);
   double lowerBand = _iBandsValue(_Symbol, _Period, InpBollingerPeriod, InpBollingerDeviation, InpBollingerShift, InpBollingerAppliedPrice, BB_BANDS_MODE_LOWER, 0);
   if(upperBand <= 0.0 || lowerBand <= 0.0) return(false);

   bool touchedLower = _TouchesLowerBand(0, lowerBand);
   bool touchedUpper = _TouchesUpperBand(0, upperBand);
   if(_UseTouchRsiOnlyMode())
   {
      if(touchedLower && _TrendAllowsDirection("call", 0) && _AllowsDirectionForMode("call", 0))
      {
         datetime nextBarTime = currentBarTime + tfSeconds;
         return(_TriggerSignalAdvanced("call", "rsi", lowerBand, currentBarTime, currentBarTime, Low[0], nextBarTime, true));
      }
      if(touchedUpper && _TrendAllowsDirection("put", 0) && _AllowsDirectionForMode("put", 0))
      {
         datetime nextBarTime2 = currentBarTime + tfSeconds;
         return(_TriggerSignalAdvanced("put", "rsi", upperBand, currentBarTime, currentBarTime, High[0], nextBarTime2, true));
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
      return(_TriggerSignalAdvanced("call", pattern, lowerBandPrice, lowerTouchTime, currentBarTime, Low[0], nextBarTime3, true));
   }
   if(upperContext && _TrendAllowsDirection("put", 0) && _IsBearishReversalPattern(0, pattern) && _AllowsDirectionForMode("put", 0))
   {
      datetime nextBarTime4 = currentBarTime + tfSeconds;
      return(_TriggerSignalAdvanced("put", pattern, upperBandPrice, upperTouchTime, currentBarTime, High[0], nextBarTime4, true));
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

   double tol = MathMax(0, InpResultTolerancePoints) * g_Point;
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
      diff / g_Point,
      closePrice,
      TimeCurrent(),
      g_skipPendingFonte);

   _SetSkipCycleState(_SkipCycleNextStateFromResult(resultValue));
   g_skipLastResult = _ToUpper(resultValue);
   g_skipLastSymbol = _Symbol;
   g_skipLastSent = g_skipPendingSent;
   if(InpEnableLog)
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
   double upperBand = _iBandsValue(_Symbol, _Period, InpBollingerPeriod, InpBollingerDeviation, InpBollingerShift, InpBollingerAppliedPrice, BB_BANDS_MODE_UPPER, shift);
   double lowerBand = _iBandsValue(_Symbol, _Period, InpBollingerPeriod, InpBollingerDeviation, InpBollingerShift, InpBollingerAppliedPrice, BB_BANDS_MODE_LOWER, shift);
   if(upperBand <= 0.0 || lowerBand <= 0.0) return;

   bool touchedLower = _TouchesLowerBand(shift, lowerBand);
   bool touchedUpper = _TouchesUpperBand(shift, upperBand);

   if(touchedLower)
   {
      g_lowerTouchActive = true;
      g_lowerTouchBarsLeft = MathMax(1, InpTouchMemoryBars);
      g_lowerTouchBandPrice = lowerBand;
      g_lowerTouchBarTime = Time[shift];
      _DrawTouchMarker(true, Time[shift], Low[shift]);
      if(InpEnableLog) Print("Bollinger: toque banda inferior detectado em ", TimeToString(Time[shift], TIME_DATE|TIME_MINUTES));
   }

   if(touchedUpper)
   {
      g_upperTouchActive = true;
      g_upperTouchBarsLeft = MathMax(1, InpTouchMemoryBars);
      g_upperTouchBandPrice = upperBand;
      g_upperTouchBarTime = Time[shift];
      _DrawTouchMarker(false, Time[shift], High[shift]);
      if(InpEnableLog) Print("Bollinger: toque banda superior detectado em ", TimeToString(Time[shift], TIME_DATE|TIME_MINUTES));
   }

   if(g_pendingActive) return;
   if(g_skipUntilLossEnabled && g_skipPendingActive) return;

   if(_UseTouchRsiOnlyMode())
   {
      if(touchedLower && _TrendAllowsDirection("call", shift) && _AllowsDirectionForMode("call", shift))
      {
         if(g_nextCandleColorConfirmEnabled)
         {
            _StartNextCandleColorPending("call", "rsi", lowerBand, Time[shift], Time[shift], Low[shift]);
            g_lowerTouchActive = false;
            g_lowerTouchBarsLeft = 0;
            return;
         }
         if(g_skipUntilLossEnabled)
         {
            if(_HandleSkipCycleCandidate("call", "rsi", lowerBand, Time[shift], Time[shift]))
            {
               g_lowerTouchActive = false;
               g_lowerTouchBarsLeft = 0;
               return;
            }
         }
         if(_ConsumeBlockedSignal("call", "rsi")) return;
         _TriggerSignal("call", "rsi", lowerBand, Time[shift]);
         g_lowerTouchActive = false;
         g_lowerTouchBarsLeft = 0;
         return;
      }

      if(touchedUpper && _TrendAllowsDirection("put", shift) && _AllowsDirectionForMode("put", shift))
      {
         if(g_nextCandleColorConfirmEnabled)
         {
            _StartNextCandleColorPending("put", "rsi", upperBand, Time[shift], Time[shift], High[shift]);
            g_upperTouchActive = false;
            g_upperTouchBarsLeft = 0;
            return;
         }
         if(g_skipUntilLossEnabled)
         {
            if(_HandleSkipCycleCandidate("put", "rsi", upperBand, Time[shift], Time[shift]))
            {
               g_upperTouchActive = false;
               g_upperTouchBarsLeft = 0;
               return;
            }
         }
         if(_ConsumeBlockedSignal("put", "rsi")) return;
         _TriggerSignal("put", "rsi", upperBand, Time[shift]);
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
   double nearTol = MathMax(0, g_bandNearToleranceCurrent) * g_Point;
   double penetration = MathMax(0, g_bandMinPenetrationCurrent) * g_Point;
   double low = Low[shift];
   double close = Close[shift];
   if(low > (lowerBand + nearTol)) return(false);
   if(penetration > 0.0 && low > (lowerBand - penetration)) return(false);
   if(InpRequireCloseInsideBand && close < lowerBand) return(false);
   return(true);
}

bool _TouchesUpperBand(int shift, double upperBand)
{
   double nearTol = MathMax(0, g_bandNearToleranceCurrent) * g_Point;
   double penetration = MathMax(0, g_bandMinPenetrationCurrent) * g_Point;
   double high = High[shift];
   double close = Close[shift];
   if(high < (upperBand - nearTol)) return(false);
   if(penetration > 0.0 && high < (upperBand + penetration)) return(false);
   if(InpRequireCloseInsideBand && close > upperBand) return(false);
   return(true);
}

void _BackfillHistoricalVisuals()
{
   int maxShift = MathMin(g_Bars - 2, _VisualHistoryBars());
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
               datetime confirmedBarTime = Time[shift - 1];
               bool allowedByNews = !_WouldBlockSignalByNewsAt(_HistoricalSignalTimestamp(shift - 1),
                                                               confirmDir,
                                                               histNextCandleConfirmPattern,
                                                               confirmedBarTime,
                                                               true);
               if(g_skipUntilLossEnabled)
               {
                  if(histSkipCycleState == BB_SKIP_SEND_NEXT &&
                     allowedByNews &&
                     _AcceptHistoricalSignalByCooldown(confirmedBarTime, histLastAcceptedSignalTime))
                  {
                     _DrawHistoricalSignal(confirmDir, histNextCandleConfirmPattern, shift - 1, histNextCandleConfirmBandPrice, histNextCandleConfirmTouchBarTime);
                     _ApplyHistoricalResultToLocalScores(histConfirmedResult, histNextCandleConfirmPattern, confirmedBarTime);
                     _RegisterScalperSignal();
                     string histConfirmedScalperResult = "";
                     if(_ResolveHistoricalScalperResult(confirmDir, shift - 1, histConfirmedScalperResult))
                        _ApplyResultToScalperScores(histConfirmedScalperResult, confirmedBarTime);
                  }
                  histSkipCycleState = _SkipCycleNextStateFromResult(histConfirmedResult);
               }
               else if(histBlockRemainingSignals > 0)
                  histBlockRemainingSignals--;
               else if(allowedByNews && _AcceptHistoricalSignalByCooldown(confirmedBarTime, histLastAcceptedSignalTime))
               {
                  _DrawHistoricalSignal(confirmDir, histNextCandleConfirmPattern, shift - 1, histNextCandleConfirmBandPrice, histNextCandleConfirmTouchBarTime);
                  _UpdateHistoricalLossBlockState(confirmDir, shift - 1, histConsecutiveLosses, histBlockRemainingSignals);
                  _ApplyHistoricalResultToLocalScores(histConfirmedResult, histNextCandleConfirmPattern, confirmedBarTime);
                  _RegisterScalperSignal();
                  string histConfirmedScalperResult2 = "";
                  if(_ResolveHistoricalScalperResult(confirmDir, shift - 1, histConfirmedScalperResult2))
                     _ApplyResultToScalperScores(histConfirmedScalperResult2, confirmedBarTime);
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

      double upperBand = _iBandsValue(_Symbol, _Period, InpBollingerPeriod, InpBollingerDeviation, InpBollingerShift, InpBollingerAppliedPrice, BB_BANDS_MODE_UPPER, shift);
      double lowerBand = _iBandsValue(_Symbol, _Period, InpBollingerPeriod, InpBollingerDeviation, InpBollingerShift, InpBollingerAppliedPrice, BB_BANDS_MODE_LOWER, shift);
      if(upperBand <= 0.0 || lowerBand <= 0.0) continue;

      bool touchedLower = _TouchesLowerBand(shift, lowerBand);
      bool touchedUpper = _TouchesUpperBand(shift, upperBand);

      if(touchedLower)
      {
         _DrawTouchMarker(true, Time[shift], Low[shift]);
         if(_UseTouchRsiOnlyMode() && _TrendAllowsDirection("call", shift) && _AllowsDirectionForMode("call", shift))
         {
            if(g_nextCandleColorConfirmEnabled)
            {
               histNextCandleConfirmActive = true;
               histNextCandleConfirmIsCall = true;
               histNextCandleConfirmBandPrice = lowerBand;
               histNextCandleConfirmTouchBarTime = Time[shift];
               histNextCandleConfirmPattern = "rsi";
               histNextCandlePatternShift = shift;
               continue;
            }
            string histResult = "";
            datetime histSignalTs = _HistoricalSignalTimestamp(shift);
            if(_ResolveHistoricalSignalResult("call", shift, histResult))
            {
               if(g_skipUntilLossEnabled)
               {
                  if(histSkipCycleState == BB_SKIP_SEND_NEXT)
                  {
                     if(!_WouldBlockSignalByNewsAt(histSignalTs, "call", "rsi", Time[shift], true) &&
                        _AcceptHistoricalSignalByCooldown(Time[shift], histLastAcceptedSignalTime))
                     {
                        _DrawHistoricalSignal("call", "rsi", shift, lowerBand, Time[shift]);
                        _ApplyHistoricalResultToLocalScores(histResult, "rsi", Time[shift - 1]);
                        _RegisterScalperSignal();
                        string histScalperResult1 = "";
                        if(_ResolveHistoricalScalperResult("call", shift, histScalperResult1))
                           _ApplyResultToScalperScores(histScalperResult1, Time[shift - 1]);
                        histSkipCycleState = _SkipCycleNextStateFromResult(histResult);
                     }
                  }
               }
               else if(histBlockRemainingSignals > 0)
                  histBlockRemainingSignals--;
               else
               {
                  if(!_WouldBlockSignalByNewsAt(histSignalTs, "call", "rsi", Time[shift], true) &&
                     _AcceptHistoricalSignalByCooldown(Time[shift], histLastAcceptedSignalTime))
                  {
                     _DrawHistoricalSignal("call", "rsi", shift, lowerBand, Time[shift]);
                     _UpdateHistoricalLossBlockState("call", shift, histConsecutiveLosses, histBlockRemainingSignals);
                     _ApplyHistoricalResultToLocalScores(histResult, "rsi", Time[shift - 1]);
                     _RegisterScalperSignal();
                     string histScalperResult2 = "";
                     if(_ResolveHistoricalScalperResult("call", shift, histScalperResult2))
                        _ApplyResultToScalperScores(histScalperResult2, Time[shift - 1]);
                  }
               }
            }
         }
         else
         {
            lowerActive = true;
            lowerBarsLeft = MathMax(1, InpTouchMemoryBars);
            lowerBandPrice = lowerBand;
            lowerTouchBarTime = Time[shift];
         }
      }

      if(touchedUpper)
      {
         _DrawTouchMarker(false, Time[shift], High[shift]);
         if(_UseTouchRsiOnlyMode() && _TrendAllowsDirection("put", shift) && _AllowsDirectionForMode("put", shift))
         {
            if(g_nextCandleColorConfirmEnabled)
            {
               histNextCandleConfirmActive = true;
               histNextCandleConfirmIsCall = false;
               histNextCandleConfirmBandPrice = upperBand;
               histNextCandleConfirmTouchBarTime = Time[shift];
               histNextCandleConfirmPattern = "rsi";
               histNextCandlePatternShift = shift;
               continue;
            }
            string histResult2 = "";
            datetime histSignalTs2 = _HistoricalSignalTimestamp(shift);
            if(_ResolveHistoricalSignalResult("put", shift, histResult2))
            {
               if(g_skipUntilLossEnabled)
               {
                  if(histSkipCycleState == BB_SKIP_SEND_NEXT)
                  {
                     if(!_WouldBlockSignalByNewsAt(histSignalTs2, "put", "rsi", Time[shift], true) &&
                        _AcceptHistoricalSignalByCooldown(Time[shift], histLastAcceptedSignalTime))
                     {
                        _DrawHistoricalSignal("put", "rsi", shift, upperBand, Time[shift]);
                        _ApplyHistoricalResultToLocalScores(histResult2, "rsi", Time[shift - 1]);
                        _RegisterScalperSignal();
                        string histScalperResult3 = "";
                        if(_ResolveHistoricalScalperResult("put", shift, histScalperResult3))
                           _ApplyResultToScalperScores(histScalperResult3, Time[shift - 1]);
                        histSkipCycleState = _SkipCycleNextStateFromResult(histResult2);
                     }
                  }
               }
               else if(histBlockRemainingSignals > 0)
                  histBlockRemainingSignals--;
               else
               {
                  if(!_WouldBlockSignalByNewsAt(histSignalTs2, "put", "rsi", Time[shift], true) &&
                     _AcceptHistoricalSignalByCooldown(Time[shift], histLastAcceptedSignalTime))
                  {
                     _DrawHistoricalSignal("put", "rsi", shift, upperBand, Time[shift]);
                     _UpdateHistoricalLossBlockState("put", shift, histConsecutiveLosses, histBlockRemainingSignals);
                     _ApplyHistoricalResultToLocalScores(histResult2, "rsi", Time[shift - 1]);
                     _RegisterScalperSignal();
                     string histScalperResult4 = "";
                     if(_ResolveHistoricalScalperResult("put", shift, histScalperResult4))
                        _ApplyResultToScalperScores(histScalperResult4, Time[shift - 1]);
                  }
               }
            }
         }
         else
         {
            upperActive = true;
            upperBarsLeft = MathMax(1, InpTouchMemoryBars);
            upperBandPrice = upperBand;
            upperTouchBarTime = Time[shift];
         }
      }

      if(_UseTouchRsiOnlyMode())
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
         datetime histSignalTs3 = _HistoricalSignalTimestamp(shift);
         if(_ResolveHistoricalSignalResult("call", shift, histResult3))
         {
            if(g_skipUntilLossEnabled)
            {
               if(histSkipCycleState == BB_SKIP_SEND_NEXT)
               {
                  if(!_WouldBlockSignalByNewsAt(histSignalTs3, "call", pattern, Time[shift], true) &&
                     _AcceptHistoricalSignalByCooldown(Time[shift], histLastAcceptedSignalTime))
                  {
                     _DrawHistoricalSignal("call", pattern, shift, lowerBandPrice, lowerTouchBarTime);
                     _ApplyHistoricalResultToLocalScores(histResult3, pattern, Time[shift - 1]);
                     _RegisterScalperSignal();
                     string histScalperResult5 = "";
                     if(_ResolveHistoricalScalperResult("call", shift, histScalperResult5))
                        _ApplyResultToScalperScores(histScalperResult5, Time[shift - 1]);
                     histSkipCycleState = _SkipCycleNextStateFromResult(histResult3);
                  }
               }
            }
            else if(histBlockRemainingSignals > 0)
               histBlockRemainingSignals--;
            else
            {
               if(!_WouldBlockSignalByNewsAt(histSignalTs3, "call", pattern, Time[shift], true) &&
                  _AcceptHistoricalSignalByCooldown(Time[shift], histLastAcceptedSignalTime))
               {
                  _DrawHistoricalSignal("call", pattern, shift, lowerBandPrice, lowerTouchBarTime);
                  _UpdateHistoricalLossBlockState("call", shift, histConsecutiveLosses, histBlockRemainingSignals);
                  _ApplyHistoricalResultToLocalScores(histResult3, pattern, Time[shift - 1]);
                  _RegisterScalperSignal();
                  string histScalperResult6 = "";
                  if(_ResolveHistoricalScalperResult("call", shift, histScalperResult6))
                     _ApplyResultToScalperScores(histScalperResult6, Time[shift - 1]);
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
         datetime histSignalTs4 = _HistoricalSignalTimestamp(shift);
         if(_ResolveHistoricalSignalResult("put", shift, histResult4))
         {
            if(g_skipUntilLossEnabled)
            {
               if(histSkipCycleState == BB_SKIP_SEND_NEXT)
               {
                  if(!_WouldBlockSignalByNewsAt(histSignalTs4, "put", pattern, Time[shift], true) &&
                     _AcceptHistoricalSignalByCooldown(Time[shift], histLastAcceptedSignalTime))
                  {
                     _DrawHistoricalSignal("put", pattern, shift, upperBandPrice, upperTouchBarTime);
                     _ApplyHistoricalResultToLocalScores(histResult4, pattern, Time[shift - 1]);
                     _RegisterScalperSignal();
                     string histScalperResult7 = "";
                     if(_ResolveHistoricalScalperResult("put", shift, histScalperResult7))
                        _ApplyResultToScalperScores(histScalperResult7, Time[shift - 1]);
                     histSkipCycleState = _SkipCycleNextStateFromResult(histResult4);
                  }
               }
            }
            else if(histBlockRemainingSignals > 0)
               histBlockRemainingSignals--;
            else
            {
               if(!_WouldBlockSignalByNewsAt(histSignalTs4, "put", pattern, Time[shift], true) &&
                  _AcceptHistoricalSignalByCooldown(Time[shift], histLastAcceptedSignalTime))
               {
                  _DrawHistoricalSignal("put", pattern, shift, upperBandPrice, upperTouchBarTime);
                  _UpdateHistoricalLossBlockState("put", shift, histConsecutiveLosses, histBlockRemainingSignals);
                  _ApplyHistoricalResultToLocalScores(histResult4, pattern, Time[shift - 1]);
                  _RegisterScalperSignal();
                  string histScalperResult8 = "";
                  if(_ResolveHistoricalScalperResult("put", shift, histScalperResult8))
                     _ApplyResultToScalperScores(histScalperResult8, Time[shift - 1]);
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
   if(dir == "unknown" || shift < 1 || shift >= g_Bars) return;
   _DrawSignalArrow(dir, Time[shift], (dir == "call" ? Low[shift] : High[shift]));
   _DrawPatternLabel(dir, pattern, Time[shift], (dir == "call" ? Low[shift] : High[shift]));
}

bool _UseCandlePatternMode()
{
   return(g_signalModeCurrent != BB_SIGNAL_TOUCH_RSI);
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

   int fastPeriod = MathMax(2, InpTrendFastEmaPeriod);
   int slowPeriod = MathMax(fastPeriod + 1, InpTrendSlowEmaPeriod);
   int lookback = MathMax(1, g_trendSlopeLookbackCurrent);
   if(shift + lookback >= g_Bars) return(0);

   double fastNow = _iMAValue(_Symbol, _Period, fastPeriod, 0, MODE_EMA, PRICE_CLOSE, shift);
   double slowNow = _iMAValue(_Symbol, _Period, slowPeriod, 0, MODE_EMA, PRICE_CLOSE, shift);
   double fastPrev = _iMAValue(_Symbol, _Period, fastPeriod, 0, MODE_EMA, PRICE_CLOSE, shift + lookback);
   double slowPrev = _iMAValue(_Symbol, _Period, slowPeriod, 0, MODE_EMA, PRICE_CLOSE, shift + lookback);
   if(fastNow <= 0.0 || slowNow <= 0.0 || fastPrev <= 0.0 || slowPrev <= 0.0) return(0);

   double minSep = MathMax(0.0, InpTrendMinSeparationPoints) * g_Point;
   double sep = MathAbs(fastNow - slowNow);
   double fastSlope = fastNow - fastPrev;
   double slowSlope = slowNow - slowPrev;

   if(sep <= minSep) return(0);
   if(fastNow > slowNow && fastSlope >= 0.0 && slowSlope >= 0.0) return(1);
   if(fastNow < slowNow && fastSlope <= 0.0 && slowSlope <= 0.0) return(-1);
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
   if(!InpEnableLossStreakBlock) return(false);
   if(g_blockRemainingSignals <= 0) return(false);
   g_blockRemainingSignals--;
   if(InpEnableLog)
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
   if(!InpEnableLossStreakBlock) return;

   string resultNorm = _ToLower(_Trim(resultValue));
   if(resultNorm == "loss")
   {
      g_consecutiveLosses++;
      if(g_consecutiveLosses >= MathMax(1, InpLossStreakThreshold))
      {
         g_blockRemainingSignals = MathMax(0, InpBlockNextSignalsCount);
         g_consecutiveLosses = 0;
         if(InpEnableLog)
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
   if(entryShift <= 0 || entryShift >= g_Bars) return(false);

   double entryPrice = Open[entryShift];
   double closePrice = Close[entryShift];
   if(entryPrice <= 0.0 || closePrice <= 0.0) return(false);

   double tol = MathMax(0, InpResultTolerancePoints) * g_Point;
   bool isCall = (_NormalizeDirection(direction) == "call");
   double diff = (isCall ? (closePrice - entryPrice) : (entryPrice - closePrice));
   resultValue = "draw";
   if(diff > tol) resultValue = "win";
   else if(diff < -tol) resultValue = "loss";
   return(true);
}

void _UpdateHistoricalLossBlockState(string direction, int signalShift, int &consecutiveLosses, int &blockRemainingSignals)
{
   if(!InpEnableLossStreakBlock) return;

   string resultValue = "";
   if(!_ResolveHistoricalSignalResult(direction, signalShift, resultValue)) return;
   if(resultValue == "loss")
   {
      consecutiveLosses++;
      if(consecutiveLosses >= MathMax(1, InpLossStreakThreshold))
      {
         blockRemainingSignals = MathMax(0, InpBlockNextSignalsCount);
         consecutiveLosses = 0;
      }
      return;
   }

   if(resultValue == "win" || resultValue == "draw")
      consecutiveLosses = 0;
}

bool _RsiAllowsDirection(string direction, int shift)
{
   if(!InpUseRsiFilter) return(true);
   if(shift < 0 || shift >= g_Bars) return(false);

   int period = MathMax(2, g_rsiPeriodCurrent);
   datetime barTime = Time[shift];
   if(barTime <= 0) return(false);

   int rsiShift = iBarShift(_Symbol, PERIOD_M15, barTime, false);
   if(rsiShift < 0) return(false);

   double rsi = _iRSIValue(_Symbol, PERIOD_M15, period, PRICE_CLOSE, rsiShift);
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
   if(bodyPts > MathMax(0.0, InpDojiMaxBodyPoints)) return(false);
   double rangePts = (High[shift] - Low[shift]) / g_Point;
   if(rangePts <= bodyPts) return(false);
   return(true);
}

bool _IsBullishEngulfing(int shift)
{
   if(shift + 1 >= g_Bars) return(false);
   double o1 = Open[shift],  c1 = Close[shift];
   double o2 = Open[shift + 1], c2 = Close[shift + 1];
   if(c1 <= o1 || c2 >= o2) return(false);
   if(_BodyPoints(shift) < InpMinBodyPoints || _BodyPoints(shift + 1) < InpMinBodyPoints) return(false);
   return(o1 <= c2 && c1 >= o2);
}

bool _IsBearishEngulfing(int shift)
{
   if(shift + 1 >= g_Bars) return(false);
   double o1 = Open[shift],  c1 = Close[shift];
   double o2 = Open[shift + 1], c2 = Close[shift + 1];
   if(c1 >= o1 || c2 <= o2) return(false);
   if(_BodyPoints(shift) < InpMinBodyPoints || _BodyPoints(shift + 1) < InpMinBodyPoints) return(false);
   return(o1 >= c2 && c1 <= o2);
}

bool _IsHaramiAlta(int shift)
{
   if(shift + 1 >= g_Bars) return(false);
   double o1 = Open[shift], c1 = Close[shift];
   double o2 = Open[shift + 1], c2 = Close[shift + 1];
   if(c1 <= o1 || c2 >= o2) return(false);
   double body1 = _BodySize(shift);
   double body2 = _BodySize(shift + 1);
   if(body1 < InpMinBodyPoints * g_Point || body2 < InpMinBodyPoints * g_Point) return(false);
   if(body1 >= body2) return(false);
   double currTop = MathMax(o1, c1);
   double currBottom = MathMin(o1, c1);
   double prevTop = MathMax(o2, c2);
   double prevBottom = MathMin(o2, c2);
   return(currTop <= prevTop && currBottom >= prevBottom);
}

bool _IsHaramiBaixa(int shift)
{
   if(shift + 1 >= g_Bars) return(false);
   double o1 = Open[shift], c1 = Close[shift];
   double o2 = Open[shift + 1], c2 = Close[shift + 1];
   if(c1 >= o1 || c2 <= o2) return(false);
   double body1 = _BodySize(shift);
   double body2 = _BodySize(shift + 1);
   if(body1 < InpMinBodyPoints * g_Point || body2 < InpMinBodyPoints * g_Point) return(false);
   if(body1 >= body2) return(false);
   double currTop = MathMax(o1, c1);
   double currBottom = MathMin(o1, c1);
   double prevTop = MathMax(o2, c2);
   double prevBottom = MathMin(o2, c2);
   return(currTop <= prevTop && currBottom >= prevBottom);
}

bool _IsHammer(int shift)
{
   double body = _BodySize(shift);
   if(body < InpMinBodyPoints * g_Point) return(false);
   double lower = _LowerWick(shift);
   double upper = _UpperWick(shift);
   double oppositeMax = MathMax(g_Point, body * _ClampHammerOppositeShadowRatio(g_oppositeShadowMaxBodyRatioCurrent));
   return(lower >= body * InpHammerShadowBodyRatio && upper <= oppositeMax);
}

bool _IsShootingStar(int shift)
{
   double body = _BodySize(shift);
   if(body < InpMinBodyPoints * g_Point) return(false);
   double lower = _LowerWick(shift);
   double upper = _UpperWick(shift);
   double oppositeMax = MathMax(g_Point, body * _ClampHammerOppositeShadowRatio(g_oppositeShadowMaxBodyRatioCurrent));
   return(upper >= body * InpHammerShadowBodyRatio && lower <= oppositeMax);
}

bool _IsPiercingLine(int shift)
{
   if(shift + 1 >= g_Bars) return(false);
   double o1 = Open[shift], c1 = Close[shift];
   double o2 = Open[shift + 1], c2 = Close[shift + 1];
   if(c1 <= o1 || c2 >= o2) return(false);
   if(_BodyPoints(shift) < InpMinBodyPoints || _BodyPoints(shift + 1) < InpMinBodyPoints) return(false);
   double midPrev = (o2 + c2) * 0.5;
   if(c1 <= midPrev) return(false);
   if(c1 >= o2) return(false);
   if(o1 > c2) return(false);
   return(true);
}

bool _IsDarkCloudCover(int shift)
{
   if(shift + 1 >= g_Bars) return(false);
   double o1 = Open[shift], c1 = Close[shift];
   double o2 = Open[shift + 1], c2 = Close[shift + 1];
   if(c1 >= o1 || c2 <= o2) return(false);
   if(_BodyPoints(shift) < InpMinBodyPoints || _BodyPoints(shift + 1) < InpMinBodyPoints) return(false);
   double midPrev = (o2 + c2) * 0.5;
   if(c1 >= midPrev) return(false);
   if(c1 <= o2) return(false);
   if(o1 < c2) return(false);
   return(true);
}

bool _IsMorningStar(int shift)
{
   if(shift + 2 >= g_Bars) return(false);
   double o0 = Open[shift], c0 = Close[shift];
   double o1 = Open[shift + 1], c1 = Close[shift + 1];
   double o2 = Open[shift + 2], c2 = Close[shift + 2];
   double body0 = _BodyPoints(shift);
   double body1 = _BodyPoints(shift + 1);
   double body2 = _BodyPoints(shift + 2);
   double smallBodyMax = MathMax(InpDojiMaxBodyPoints * 2.0, InpMinBodyPoints * 0.6);
   if(c0 <= o0 || c2 >= o2) return(false);
   if(body0 < InpMinBodyPoints || body2 < InpMinBodyPoints) return(false);
   if(body1 > smallBodyMax) return(false);
   if(MathMin(o1, c1) > c2) return(false);
   if(c0 <= ((o2 + c2) * 0.5)) return(false);
   return(true);
}

bool _IsEveningStar(int shift)
{
   if(shift + 2 >= g_Bars) return(false);
   double o0 = Open[shift], c0 = Close[shift];
   double o1 = Open[shift + 1], c1 = Close[shift + 1];
   double o2 = Open[shift + 2], c2 = Close[shift + 2];
   double body0 = _BodyPoints(shift);
   double body1 = _BodyPoints(shift + 1);
   double body2 = _BodyPoints(shift + 2);
   double smallBodyMax = MathMax(InpDojiMaxBodyPoints * 2.0, InpMinBodyPoints * 0.6);
   if(c0 >= o0 || c2 <= o2) return(false);
   if(body0 < InpMinBodyPoints || body2 < InpMinBodyPoints) return(false);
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
   return(_BodySize(shift) / g_Point);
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
   string dir = _NormalizeDirection(direction);
   _TriggerSignalAdvanced(direction,
                          pattern,
                          bandPrice,
                          touchBarTime,
                          Time[1],
                          (dir == "call" ? Low[1] : High[1]),
                          Time[0],
                          false);
}

double _EntryPriceForDirection(string direction)
{
   string dir = _NormalizeDirection(direction);
   if(dir == "call")
   {
      double askNow = _SymbolAsk();
      if(askNow <= 0.0)
      {
         MqlTick tick;
         if(SymbolInfoTick(_Symbol, tick))
            askNow = tick.ask;
      }
      return(askNow);
   }

   double bidNow = _SymbolBid();
   if(bidNow <= 0.0)
   {
      MqlTick tick;
      if(SymbolInfoTick(_Symbol, tick))
         bidNow = tick.bid;
   }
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
   double minLot = 0.01;
   double maxLot = requestedLots;
   double stepLot = 0.01;
   SymbolInfoDouble(_Symbol, SYMBOL_VOLUME_MIN, minLot);
   SymbolInfoDouble(_Symbol, SYMBOL_VOLUME_MAX, maxLot);
   SymbolInfoDouble(_Symbol, SYMBOL_VOLUME_STEP, stepLot);

   if(stepLot <= 0.0)
      stepLot = 0.01;
   if(maxLot <= 0.0)
      maxLot = MathMax(minLot, requestedLots);

   double lots = requestedLots;
   if(lots < minLot)
      lots = minLot;
   if(lots > maxLot)
      lots = maxLot;

   double steps = MathFloor(((lots - minLot) / stepLot) + 0.0000001);
   lots = minLot + (steps * stepLot);
   if(lots < minLot)
      lots = minLot;
   if(lots > maxLot)
      lots = maxLot;

   return(NormalizeDouble(lots, _VolumeDigitsFromStep(stepLot)));
}

bool _ScalperRunnerEnabled()
{
   return(InpEnableScalperMode && InpEnableScalperRunnerOrder);
}

bool _ScalperSupportsRunnerOrders()
{
   long marginMode = AccountInfoInteger(ACCOUNT_MARGIN_MODE);
   return(marginMode == ACCOUNT_MARGIN_MODE_RETAIL_HEDGING);
}

bool _ScalperSupportsIndependentPositions()
{
   long marginMode = AccountInfoInteger(ACCOUNT_MARGIN_MODE);
   return(marginMode == ACCOUNT_MARGIN_MODE_RETAIL_HEDGING);
}

string _BuildScalperOrderComment(string baseComment, string signalDir)
{
   string dir = _NormalizeDirection(signalDir);
   if(dir != "call" && dir != "put")
      return(baseComment);
   return(baseComment + " sig=" + dir);
}

string _ExtractScalperSignalDirection(string comment, string fallbackDir)
{
   string text = _ToLower(_Trim(comment));
   if(StringFind(text, "sig=call") >= 0) return("call");
   if(StringFind(text, "sig=put") >= 0) return("put");
   return(_NormalizeDirection(fallbackDir));
}

string _ScalperOppositeSignalModeText()
{
   if(InpScalperOppositeSignalMode == BB_SCALPER_OPPOSITE_IGNORE)
      return("ignorar");
   if(InpScalperOppositeSignalMode == BB_SCALPER_OPPOSITE_KEEP_ALL)
      return("abrir_indep");
   return("reverter");
}

bool _SendScalperMarketOrder(string dir,
                             double volume,
                             double price,
                             double sl,
                             double tp,
                             string comment,
                             string signalKey,
                             string pattern)
{
   bool sent = false;
   ResetLastError();
   if(dir == "call")
      sent = g_trade.Buy(volume, _Symbol, price, sl, tp, comment);
   else
      sent = g_trade.Sell(volume, _Symbol, price, sl, tp, comment);

   if(!sent)
   {
      Print("Scalper falhou: sym=", _Symbol,
            " dir=", dir,
            " pattern=", pattern,
            " comment=", comment,
            " signal_key=", signalKey,
            " retcode=", IntegerToString((int)g_trade.ResultRetcode()),
            " desc=", g_trade.ResultRetcodeDescription(),
            " err=", IntegerToString(GetLastError()));
      return(false);
   }
   return(true);
}

void _ManageScalperRunnerPositions()
{
   if(!_ScalperRunnerEnabled()) return;
   if(!_ScalperSupportsRunnerOrders()) return;

   double pointValue = _ScalperPointValue();
   if(pointValue <= 0.0) return;

   long digitsLong = _Digits;
   SymbolInfoInteger(_Symbol, SYMBOL_DIGITS, digitsLong);
   int digitsLocal = (int)digitsLong;

   long stopsLevelLong = 0;
   SymbolInfoInteger(_Symbol, SYMBOL_TRADE_STOPS_LEVEL, stopsLevelLong);
   double stopGap = MathMax(0, (int)stopsLevelLong) * pointValue;

   double bid = _SymbolBid();
   double ask = _SymbolAsk();
   if(bid <= 0.0 || ask <= 0.0)
   {
      MqlTick tick;
      if(SymbolInfoTick(_Symbol, tick))
      {
         bid = tick.bid;
         ask = tick.ask;
      }
   }
   if(bid <= 0.0 || ask <= 0.0) return;

   int bePoints = MathMax(1, InpScalperRunnerBreakEvenPoints);
   int trailStep = MathMax(1, InpScalperRunnerTrailStepPoints);

   for(int i = PositionsTotal() - 1; i >= 0; i--)
   {
      ulong ticket = PositionGetTicket(i);
      if(ticket == 0 || !PositionSelectByTicket(ticket))
         continue;
      if(PositionGetString(POSITION_SYMBOL) != _Symbol)
         continue;
      if((long)PositionGetInteger(POSITION_MAGIC) != BB_SCALPER_MAGIC)
         continue;

      string comment = PositionGetString(POSITION_COMMENT);
      if(StringFind(comment, "BB Scalper Runner") < 0)
         continue;

      ENUM_POSITION_TYPE posType = (ENUM_POSITION_TYPE)PositionGetInteger(POSITION_TYPE);
      bool isBuy = (posType == POSITION_TYPE_BUY);
      if(!isBuy && posType != POSITION_TYPE_SELL)
         continue;

      double entryPrice = PositionGetDouble(POSITION_PRICE_OPEN);
      double currentSl = PositionGetDouble(POSITION_SL);
      double favorablePoints = (isBuy ? ((bid - entryPrice) / pointValue) : ((entryPrice - ask) / pointValue));
      if(favorablePoints < bePoints)
         continue;

      int lockedSteps = (int)MathFloor((favorablePoints - bePoints) / trailStep);
      if(lockedSteps < 0) lockedSteps = 0;

      double desiredSl = entryPrice;
      if(isBuy)
         desiredSl = entryPrice + (lockedSteps * trailStep * pointValue);
      else
         desiredSl = entryPrice - (lockedSteps * trailStep * pointValue);

      if(isBuy)
      {
         double maxAllowedSl = bid - stopGap;
         if(stopGap > 0.0)
            desiredSl = MathMin(desiredSl, maxAllowedSl);
         desiredSl = NormalizeDouble(desiredSl, digitsLocal);
         if(desiredSl <= 0.0 || desiredSl >= bid) continue;
         if(currentSl > 0.0 && desiredSl <= (currentSl + (pointValue * 0.5))) continue;
      }
      else
      {
         double minAllowedSl = ask + stopGap;
         if(stopGap > 0.0)
            desiredSl = MathMax(desiredSl, minAllowedSl);
         desiredSl = NormalizeDouble(desiredSl, digitsLocal);
         if(desiredSl <= ask) continue;
         if(currentSl > 0.0 && desiredSl >= (currentSl - (pointValue * 0.5))) continue;
      }

      if(g_trade.PositionModify(ticket, desiredSl, 0.0) && InpEnableLog)
         Print("Scalper runner ajustado: ticket=", (string)ticket,
               " sl=", DoubleToString(desiredSl, digitsLocal),
               " fav_pts=", DoubleToString(favorablePoints, 1));
   }
}

void _GetScalperOpenPositionState(string desiredDir,
                                  bool &hasForeignPosition,
                                  bool &hasSameDirection,
                                  bool &hasOppositeDirection,
                                  int &scalperPositionCount)
{
   hasForeignPosition = false;
   hasSameDirection = false;
   hasOppositeDirection = false;
   scalperPositionCount = 0;

   string normalizedDir = _NormalizeDirection(desiredDir);
   for(int i = PositionsTotal() - 1; i >= 0; i--)
   {
      ulong ticket = PositionGetTicket(i);
      if(ticket == 0 || !PositionSelectByTicket(ticket))
         continue;
      if(PositionGetString(POSITION_SYMBOL) != _Symbol)
         continue;

      long magic = PositionGetInteger(POSITION_MAGIC);
      if(magic != BB_SCALPER_MAGIC)
      {
         hasForeignPosition = true;
         continue;
      }

      ENUM_POSITION_TYPE posType = (ENUM_POSITION_TYPE)PositionGetInteger(POSITION_TYPE);
      string posDir = "";
      if(posType == POSITION_TYPE_BUY)
         posDir = "call";
      else if(posType == POSITION_TYPE_SELL)
         posDir = "put";
      else
         continue;

      scalperPositionCount++;
      string signalDir = _ExtractScalperSignalDirection(PositionGetString(POSITION_COMMENT), posDir);
      if(signalDir == normalizedDir)
         hasSameDirection = true;
      else
         hasOppositeDirection = true;
   }
}

bool _CloseOpenScalperPositions(string desiredDir, string signalKey, string pattern)
{
   ulong tickets[];
   int count = 0;
   for(int i = PositionsTotal() - 1; i >= 0; i--)
   {
      ulong ticket = PositionGetTicket(i);
      if(ticket == 0 || !PositionSelectByTicket(ticket))
         continue;
      if(PositionGetString(POSITION_SYMBOL) != _Symbol)
         continue;
      if((long)PositionGetInteger(POSITION_MAGIC) != BB_SCALPER_MAGIC)
         continue;
      ArrayResize(tickets, count + 1);
      tickets[count] = ticket;
      count++;
   }

   if(count <= 0)
      return(true);

   g_trade.SetExpertMagicNumber(BB_SCALPER_MAGIC);
   g_trade.SetDeviationInPoints(20);
   g_trade.SetTypeFillingBySymbol(_Symbol);

   for(int i = 0; i < count; i++)
   {
      ulong ticket = tickets[i];
      if(ticket == 0 || !PositionSelectByTicket(ticket))
         continue;

      ENUM_POSITION_TYPE posType = (ENUM_POSITION_TYPE)PositionGetInteger(POSITION_TYPE);
      string closeDir = (posType == POSITION_TYPE_BUY ? "call" : "put");
      double volume = PositionGetDouble(POSITION_VOLUME);
      if(!g_trade.PositionClose(ticket))
      {
         Print("Scalper reversao falhou ao fechar: sym=", _Symbol,
               " close_dir=", closeDir,
               " target_dir=", desiredDir,
               " volume=", DoubleToString(volume, 2),
               " ticket=", (string)ticket,
               " pattern=", pattern,
               " signal_key=", signalKey,
               " retcode=", IntegerToString((int)g_trade.ResultRetcode()),
               " desc=", g_trade.ResultRetcodeDescription(),
               " err=", IntegerToString(GetLastError()));
         return(false);
      }

      if(InpEnableLog)
         Print("Scalper reversao: posicao fechada em ", _Symbol,
               " close_dir=", closeDir,
               " target_dir=", desiredDir,
               " volume=", DoubleToString(volume, 2),
               " ticket=", (string)ticket,
               " signal_key=", signalKey);
   }
   return(true);
}

void _EnsureScalperMgmtLevelSessionPnLSize()
{
   int desired = MathMax(1, _ScalperMgmtMaxLevels());
   int current = ArraySize(g_scalperMgmtLevelSessionPnL);
   if(current >= desired)
      return;
   ArrayResize(g_scalperMgmtLevelSessionPnL, desired);
   for(int i = current; i < desired; i++)
      g_scalperMgmtLevelSessionPnL[i] = 0.0;
}

void _AddScalperMgmtLevelSessionPnL(int displayLevel, double profitMoney)
{
   if(displayLevel < 1)
      return;
   _EnsureScalperMgmtLevelSessionPnLSize();
   int levelIndex = displayLevel - 1;
   if(levelIndex >= ArraySize(g_scalperMgmtLevelSessionPnL))
      return;
   g_scalperMgmtLevelSessionPnL[levelIndex] += profitMoney;
}

double _GetScalperMgmtLevelSessionPnL(int displayLevel)
{
   if(displayLevel < 1)
      return(0.0);
   _EnsureScalperMgmtLevelSessionPnLSize();
   int levelIndex = displayLevel - 1;
   if(levelIndex >= ArraySize(g_scalperMgmtLevelSessionPnL))
      return(0.0);
   return(g_scalperMgmtLevelSessionPnL[levelIndex]);
}

string _WhatsappHttpMethod()
{
   string method = _ToUpper(_Trim(InpWhatsappHttpMethod));
   if(method != "GET" && method != "POST")
      method = "POST";
   return(method);
}

string _WhatsappUrlEncode(string value)
{
   string out = "";
   string src = value;
   int len = StringLen(src);
   for(int i = 0; i < len; i++)
   {
      ushort ch = (ushort)StringGetCharacter(src, i);
      if((ch >= '0' && ch <= '9') ||
         (ch >= 'A' && ch <= 'Z') ||
         (ch >= 'a' && ch <= 'z') ||
         ch == '-' || ch == '_' || ch == '.' || ch == '~')
      {
         out += StringSubstr(src, i, 1);
      }
      else if(ch == ' ')
         out += "%20";
      else if(ch == '\r')
         out += "%0D";
      else if(ch == '\n')
         out += "%0A";
      else
         out += StringFormat("%%%02X", (int)(ch & 0xFF));
   }
   return(out);
}

int _WhatsappTargetCount(string &targets[])
{
   ArrayResize(targets, 0);
   string raw = _Trim(InpWhatsappNumbers);
   if(StringLen(raw) == 0)
      return(0);

   string parts[];
   int count = StringSplit(raw, ',', parts);
   if(count <= 0)
   {
      ArrayResize(targets, 1);
      targets[0] = raw;
      return(1);
   }

   int valid = 0;
   for(int i = 0; i < count; i++)
   {
      string number = _Trim(parts[i]);
      if(StringLen(number) == 0)
         continue;
      ArrayResize(targets, valid + 1);
      targets[valid] = number;
      valid++;
   }
   return(valid);
}

bool _SendWhatsappMessageToNumber(string number, string message)
{
   string baseUrl = _Trim(InpWhatsappApiUrl);
   number = _Trim(number);
   if(StringLen(baseUrl) == 0 || StringLen(number) == 0)
      return(false);

   string payload = "number=" + _WhatsappUrlEncode(number) + "&message=" + _WhatsappUrlEncode(message);
   string method = _WhatsappHttpMethod();
   string url = baseUrl;
   string headers = "Content-Type: application/x-www-form-urlencoded\r\n";
   char data[];
   ArrayResize(data, 0);
   if(method == "GET")
      url += (StringFind(url, "?") >= 0 ? "&" : "?") + payload;
   else
      StringToCharArray(payload, data, 0, StringLen(payload));

   char result[];
   ArrayResize(result, 0);
   string responseHeaders = "";
   ResetLastError();
   int httpCode = WebRequest(method, url, headers, MathMax(1000, InpWhatsappTimeoutMs), data, result, responseHeaders);
   if(httpCode < 200 || httpCode >= 300)
   {
      if(InpEnableLog)
         Print("WhatsApp falhou: numero=", number,
               " http=", httpCode,
               " err=", IntegerToString(GetLastError()));
      return(false);
   }
   return(true);
}

bool _SendWhatsappMessage(string message)
{
   if(!InpEnableWhatsappNotify || StringLen(_Trim(message)) == 0)
      return(false);

   string targets[];
   int targetCount = _WhatsappTargetCount(targets);
   if(targetCount <= 0)
   {
      if(InpEnableLog)
         Print("WhatsApp nao enviado: numeros vazios.");
      return(false);
   }

   bool anyOk = false;
   for(int i = 0; i < targetCount; i++)
   {
      if(_SendWhatsappMessageToNumber(targets[i], message))
         anyOk = true;
   }
   return(anyOk);
}

string _WhatsappDirectionLabel(string direction)
{
   string dir = _NormalizeDirection(direction);
   if(dir == "call") return("COMPRA");
   if(dir == "put") return("VENDA");
   return(_ToUpper(dir));
}

string _FormatAccountMoneyText(double amount)
{
   return(DoubleToString(amount, 2) + " " + AccountInfoString(ACCOUNT_CURRENCY));
}

string _FormatSignedAccountMoneyText(double amount)
{
   string sign = (amount > 0.0 ? "+" : "");
   return(sign + _FormatAccountMoneyText(amount));
}

string _ReadSignalRsiValue(int shift = 1)
{
   double rsiValue = 0.0;
   if(_EnsureRsiHandle(_Period, g_rsiPeriodCurrent, PRICE_CLOSE))
      _ReadSingleBuffer(g_rsiHandle, 0, shift, rsiValue);
   if(rsiValue <= 0.0)
      return("-");
   return(DoubleToString(rsiValue, 1));
}

string _BuildWhatsappOpenReason(string signalDir, string pattern)
{
   string dirLabel = _WhatsappDirectionLabel(signalDir);
   string bandTouch = (_NormalizeDirection(signalDir) == "call" ? "banda inferior" : "banda superior");
   string patternLabel = _PatternShortLabel(pattern);
   string rsiText = _ReadSignalRsiValue(1);
   string modeName = _SignalModeName(g_signalModeCurrent);
   string p = _ToLower(_Trim(pattern));

   if(p == "rsi" || !_UseCandlePatternMode())
      return("Ordem de " + dirLabel + " por toque na " + bandTouch + " com RSI " + rsiText + " (modo " + modeName + ")");

   if(!_UseRsiInCurrentMode())
      return("Ordem de " + dirLabel + " por toque na " + bandTouch + " com padrao " + patternLabel + " (modo " + modeName + ")");

   return("Ordem de " + dirLabel + " por toque na " + bandTouch + " com RSI " + rsiText + " e padrao " + patternLabel + " (modo " + modeName + ")");
}

string _WhatsappSgBlockText(int level, int hand)
{
   if(!_ScalperMgmtEnabled())
      return("Gestao SG: OFF");
   return("Nivel " + IntegerToString(level) + " | Mao " + IntegerToString(hand));
}

string _WhatsappNextLotText(double nextLots, double fallbackLots)
{
   double lots = (nextLots > 0.0 ? nextLots : fallbackLots);
   if(lots <= 0.0)
      return("base");
   return(DoubleToString(lots, 2));
}

double _PreviewBaseScalperLots(int tpPoints, int slPoints)
{
   int savedLevel = g_scalperMgmtLevel;
   int savedHand = g_scalperMgmtHand;
   double savedNextRisk = g_scalperMgmtNextRiskMoney;
   double savedNextLots = g_scalperMgmtNextLots;
   bool savedPending = g_scalperMgmtPendingEntry;

   g_scalperMgmtLevel = 1;
   g_scalperMgmtHand = 1;
   g_scalperMgmtNextRiskMoney = 0.0;
   g_scalperMgmtNextLots = 0.0;
   g_scalperMgmtPendingEntry = false;

   double volume = 0.0;
   string lotMode = "";
   double expectedTpMoney = 0.0;
   double expectedSlMoney = 0.0;
   _ResolveScalperAutoLots(tpPoints, slPoints, volume, lotMode, expectedTpMoney, expectedSlMoney);

   g_scalperMgmtLevel = savedLevel;
   g_scalperMgmtHand = savedHand;
   g_scalperMgmtNextRiskMoney = savedNextRisk;
   g_scalperMgmtNextLots = savedNextLots;
   g_scalperMgmtPendingEntry = savedPending;
   return(volume);
}

void _NotifyWhatsappOrderOpened(string signalDir,
                                string execDir,
                                string pattern,
                                double volume,
                                double price,
                                double sl,
                                double tp,
                                int tpPoints,
                                int slPoints,
                                double expectedTpMoney,
                                double expectedSlMoney,
                                int sgLevel,
                                int sgHand)
{
   if(!InpEnableWhatsappNotify || !InpWhatsappNotifyOnOpen)
      return;

   long digitsLong = _Digits;
   SymbolInfoInteger(_Symbol, SYMBOL_DIGITS, digitsLong);
   int digitsLocal = (int)digitsLong;

   string message =
      "BOLLINGER MT5 - ORDEM ABERTA\n" +
      "Ativo: " + _Symbol + " " + _GetTimeframeString() + "\n" +
      _BuildWhatsappOpenReason(signalDir, pattern) + "\n" +
      "Execucao: " + _WhatsappDirectionLabel(execDir) + "\n" +
      "Lote: " + DoubleToString(volume, 2) + "\n" +
      "Preco: " + DoubleToString(price, digitsLocal) + "\n" +
      "Alvo: " + IntegerToString(tpPoints) + " pts (" + _FormatAccountMoneyText(expectedTpMoney) + ")\n" +
      "Stop: " + IntegerToString(slPoints) + " pts (" + _FormatAccountMoneyText(expectedSlMoney) + ")\n" +
      "TP preco: " + DoubleToString(tp, digitsLocal) + "\n" +
      "SL preco: " + DoubleToString(sl, digitsLocal) + "\n" +
      _WhatsappSgBlockText(sgLevel, sgHand);

   _SendWhatsappMessage(message);
}

void _NotifyWhatsappMgmtAdvanced(int oldLevel,
                                 int oldHand,
                                 int newLevel,
                                 int newHand,
                                 string triggerResult,
                                 double nextLots,
                                 double fallbackLots)
{
   if(!InpEnableWhatsappNotify || !InpWhatsappNotifyOnMgmtChange)
      return;
   if(!_ScalperMgmtEnabled())
      return;
   if(newLevel < oldLevel || (newLevel == oldLevel && newHand <= oldHand))
      return;

   string advanceText = "";
   if(newLevel > oldLevel)
      advanceText = "Subiu para Nivel " + IntegerToString(newLevel) + " Mao " + IntegerToString(newHand);
   else
      advanceText = "Subiu para Mao " + IntegerToString(newHand) + " (Soros) no Nivel " + IntegerToString(newLevel);

   string message =
      "BOLLINGER MT5 - GESTAO SG AVANCOU\n" +
      "Ativo: " + _Symbol + "\n" +
      "De: Nivel " + IntegerToString(oldLevel) + " Mao " + IntegerToString(oldHand) + "\n" +
      "Para: Nivel " + IntegerToString(newLevel) + " Mao " + IntegerToString(newHand) + "\n" +
      advanceText + "\n" +
      "Motivo: " + _ToUpper(_Trim(triggerResult)) + "\n" +
      "Proximo lote: " + _WhatsappNextLotText(nextLots, fallbackLots);

   _SendWhatsappMessage(message);
}

void _NotifyWhatsappOrderClosed(string signalDir,
                                string resultValue,
                                long dealReason,
                                double netProfit,
                                double closedLots,
                                int closedLevel,
                                int closedHand,
                                int nextLevel,
                                int nextHand,
                                double nextLots,
                                double fallbackLots,
                                int tpPoints,
                                int slPoints)
{
   if(!InpEnableWhatsappNotify || !InpWhatsappNotifyOnClose)
      return;

   string resultLabel = "FECHAMENTO";
   if(dealReason == DEAL_REASON_TP || _ToLower(_Trim(resultValue)) == "win")
      resultLabel = "TAKE";
   else if(dealReason == DEAL_REASON_SL || _ToLower(_Trim(resultValue)) == "loss")
      resultLabel = "LOSS";

   double sessionLevelPnL = _GetScalperMgmtLevelSessionPnL(closedLevel);
   string sessionText = _FormatSignedAccountMoneyText(sessionLevelPnL);
   string resultMoneyText = _FormatSignedAccountMoneyText(netProfit);

   string message =
      "BOLLINGER MT5 - ORDEM FECHADA\n" +
      "Ativo: " + _Symbol + "\n" +
      "Direcao: " + _WhatsappDirectionLabel(signalDir) + "\n" +
      "Resultado: " + resultLabel + " (" + _ToUpper(_Trim(resultValue)) + ")\n" +
      "Valor: " + resultMoneyText + "\n" +
      "Volume: " + DoubleToString(closedLots, 2) + "\n" +
      _WhatsappSgBlockText(closedLevel, closedHand) + "\n" +
      "Sessao do nivel: " + sessionText;

   if(_ScalperMgmtEnabled())
   {
      message += "\nProxima gestao: Nivel " + IntegerToString(nextLevel) +
                 " | Mao " + IntegerToString(nextHand);
      message += "\nProximo lote: " + _WhatsappNextLotText(nextLots, fallbackLots);
      if(tpPoints > 0 || slPoints > 0)
         message += "\nReferencia TP/SL: " + IntegerToString(tpPoints) + "/" + IntegerToString(slPoints) + " pts";
   }

   _SendWhatsappMessage(message);
}

bool _TryOpenScalperTrade(string direction, string signalKey, string pattern)
{
   string signalDir = _NormalizeDirection(direction);
   if(signalDir == "unknown")
      return(false);
   string dir = _ResolveScalperTradeDirection(direction);

   bool hasForeignPosition = false;
   bool hasSameDirection = false;
   bool hasOppositeDirection = false;
   int scalperPositionCount = 0;
   _GetScalperOpenPositionState(signalDir, hasForeignPosition, hasSameDirection, hasOppositeDirection, scalperPositionCount);

   if(_ScalperMgmtEnabled() && scalperPositionCount > 0 && InpScalperOppositeSignalMode == BB_SCALPER_OPPOSITE_KEEP_ALL)
   {
      if(InpEnableLog)
         Print("Scalper SG ignorado: gestao Soros/Gale nao permite empilhar posicoes em paralelo em ", _Symbol,
               " signal_key=", signalKey);
      return(false);
   }

   if(hasForeignPosition)
   {
      if(InpEnableLog)
         Print("Scalper ignorado: ja existe posicao aberta nao-scalper em ", _Symbol, " signal_key=", signalKey);
      return(false);
   }

   if(scalperPositionCount > 0 && hasOppositeDirection)
   {
      if(InpScalperOppositeSignalMode == BB_SCALPER_OPPOSITE_KEEP_ALL)
      {
         if(!_ScalperSupportsIndependentPositions())
         {
            if(InpEnableLog)
               Print("Scalper ignorado: modo abrir independente requer conta hedging em ", _Symbol,
                     " signal_key=", signalKey);
            return(false);
         }
      }
      else if(InpScalperOppositeSignalMode == BB_SCALPER_OPPOSITE_IGNORE)
      {
         if(InpEnableLog)
            Print("Scalper ignorado: sinal contrario detectado com posicao aberta em ", _Symbol,
                  " modo=", _ScalperOppositeSignalModeText(),
                  " signal_key=", signalKey);
         return(false);
      }
      else if(!_CloseOpenScalperPositions(dir, signalKey, pattern))
         return(false);
   }

   if(scalperPositionCount > 0 && hasSameDirection && !hasOppositeDirection)
   {
      if(InpScalperOppositeSignalMode == BB_SCALPER_OPPOSITE_KEEP_ALL)
      {
         if(!_ScalperSupportsIndependentPositions())
         {
            if(InpEnableLog)
               Print("Scalper ignorado: modo abrir independente requer conta hedging em ", _Symbol,
                     " signal_key=", signalKey);
            return(false);
         }
      }
      else
      {
         if(InpEnableLog)
            Print("Scalper mantido: sinal a favor com posicao aberta em ", _Symbol,
                  " modo=", _ScalperOppositeSignalModeText(),
                  " signal_key=", signalKey);
         return(false);
      }
   }

   double pointValue = _ScalperPointValue();
   if(pointValue <= 0.0)
   {
      if(InpEnableLog)
         Print("Scalper falhou: point invalido para ", _Symbol, " signal_key=", signalKey);
      return(false);
   }

   long digitsLong = _Digits;
   SymbolInfoInteger(_Symbol, SYMBOL_DIGITS, digitsLong);
   int digitsLocal = (int)digitsLong;

   long stopsLevelLong = 0;
   SymbolInfoInteger(_Symbol, SYMBOL_TRADE_STOPS_LEVEL, stopsLevelLong);
   int minStopPoints = (int)MathMax(0, stopsLevelLong);
   int tpPoints = 0;
   int slPoints = 0;
   bool atrTpApplied = false;
   bool atrSlApplied = false;
   int atrShift = (g_Bars > 1 ? 1 : 0);
   _ResolveScalperRiskPoints(atrShift, minStopPoints, tpPoints, slPoints, atrTpApplied, atrSlApplied);

   double volume = 0.0;
   string lotMode = "fixo";
   double expectedTpMoney = 0.0;
   double expectedSlMoney = 0.0;
   _ResolveScalperAutoLots(tpPoints, slPoints, volume, lotMode, expectedTpMoney, expectedSlMoney);
   if(volume <= 0.0)
   {
      if(InpEnableLog)
         Print("Scalper falhou: lote invalido ", DoubleToString(InpScalperLots, 2), " em ", _Symbol);
      return(false);
   }

   double price = _EntryPriceForDirection(dir);
   if(price <= 0.0)
   {
      if(InpEnableLog)
         Print("Scalper falhou: preco de entrada invalido em ", _Symbol, " signal_key=", signalKey);
      return(false);
   }

   double sl = 0.0;
   double tp = 0.0;
   if(dir == "call")
   {
      sl = NormalizeDouble(price - (slPoints * pointValue), digitsLocal);
      tp = NormalizeDouble(price + (tpPoints * pointValue), digitsLocal);
   }
   else
   {
      sl = NormalizeDouble(price + (slPoints * pointValue), digitsLocal);
      tp = NormalizeDouble(price - (tpPoints * pointValue), digitsLocal);
   }

   g_trade.SetExpertMagicNumber(BB_SCALPER_MAGIC);
   g_trade.SetDeviationInPoints(20);
   g_trade.SetTypeFillingBySymbol(_Symbol);

   string tpComment = _BuildScalperOrderComment("BB Scalper TP", signalDir);
   if(!_SendScalperMarketOrder(dir, volume, price, sl, tp, tpComment, signalKey, pattern))
      return(false);
   if(_ScalperMgmtEnabled())
      _SetScalperMgmtPendingEntry(expectedSlMoney, expectedTpMoney, volume, g_scalperMgmtLevel, g_scalperMgmtHand);
   else
      _ClearScalperMgmtPendingEntry();

   _NotifyWhatsappOrderOpened(signalDir,
                              dir,
                              pattern,
                              volume,
                              price,
                              sl,
                              tp,
                              tpPoints,
                              slPoints,
                              expectedTpMoney,
                              expectedSlMoney,
                              g_scalperMgmtLevel,
                              g_scalperMgmtHand);

   Print("Scalper aberto: sym=", _Symbol,
         " signal_dir=", signalDir,
         " exec_dir=", dir,
         " lot=", DoubleToString(volume, 2),
         " entry=", DoubleToString(price, digitsLocal),
         " tp=", DoubleToString(tp, digitsLocal),
         " sl=", DoubleToString(sl, digitsLocal),
         " tp_mode=", (atrTpApplied ? "atr" : "fixo"),
         " sl_mode=", (atrSlApplied ? "atr" : "fixo"),
         " lot_mode=", lotMode,
         " exp_tp_money=", DoubleToString(expectedTpMoney, 2),
         " exp_sl_money=", DoubleToString(expectedSlMoney, 2),
         " pattern=", pattern,
         " signal_key=", signalKey);

   if(_ScalperRunnerEnabled())
   {
      if(_ScalperSupportsRunnerOrders())
      {
         double runnerPrice = _EntryPriceForDirection(dir);
         if(runnerPrice > 0.0)
         {
            string runnerComment = _BuildScalperOrderComment("BB Scalper Runner", signalDir);
            if(_SendScalperMarketOrder(dir, volume, runnerPrice, sl, 0.0, runnerComment, signalKey, pattern))
            {
               Print("Scalper runner aberto: sym=", _Symbol,
                     " dir=", dir,
                     " lot=", DoubleToString(volume, 2),
                     " entry=", DoubleToString(runnerPrice, digitsLocal),
                     " sl=", DoubleToString(sl, digitsLocal),
                     " be=", IntegerToString(MathMax(1, InpScalperRunnerBreakEvenPoints)),
                     " trail=", IntegerToString(MathMax(1, InpScalperRunnerTrailStepPoints)),
                     " signal_key=", signalKey);
            }
         }
      }
      else if(InpEnableLog)
         Print("Scalper runner ignorado: conta sem hedge/multiplas posicoes em ", _Symbol);
   }
   return(true);
}

void OnTradeTransaction(const MqlTradeTransaction &trans,
                        const MqlTradeRequest &request,
                        const MqlTradeResult &result)
{
   if(trans.type != TRADE_TRANSACTION_DEAL_ADD || trans.deal <= 0)
      return;
   if(!HistoryDealSelect(trans.deal))
      return;

   string dealSymbol = HistoryDealGetString(trans.deal, DEAL_SYMBOL);
   if(dealSymbol != _Symbol)
      return;

   long magic = HistoryDealGetInteger(trans.deal, DEAL_MAGIC);
   if(magic != BB_SCALPER_MAGIC)
      return;

   ENUM_DEAL_ENTRY entry = (ENUM_DEAL_ENTRY)HistoryDealGetInteger(trans.deal, DEAL_ENTRY);
   string comment = HistoryDealGetString(trans.deal, DEAL_COMMENT);
   ulong positionId = (ulong)HistoryDealGetInteger(trans.deal, DEAL_POSITION_ID);

   if(entry == DEAL_ENTRY_IN)
   {
      if(StringFind(comment, "BB Scalper TP") >= 0)
      {
         _TrackScalperTpPosition(positionId);
         _RegisterScalperMgmtTrackedPosition(positionId);
      }
      return;
   }

   if(entry != DEAL_ENTRY_OUT && entry != DEAL_ENTRY_OUT_BY)
      return;

   bool isScalperTpPosition = (StringFind(comment, "BB Scalper TP") >= 0);
   if(!isScalperTpPosition)
      isScalperTpPosition = _ConsumeTrackedScalperTpPosition(positionId);
   else
      _ConsumeTrackedScalperTpPosition(positionId);

   if(!isScalperTpPosition)
      return;

   double mgmtStakeMoney = 0.0;
   double mgmtProfitMoney = 0.0;
   double mgmtLots = 0.0;
   int mgmtLevel = 1;
   int mgmtHand = 1;
   bool hasMgmtTracked = _ConsumeScalperMgmtTrackedPosition(positionId, mgmtStakeMoney, mgmtProfitMoney, mgmtLots, mgmtLevel, mgmtHand);

   ENUM_DEAL_REASON reason = (ENUM_DEAL_REASON)HistoryDealGetInteger(trans.deal, DEAL_REASON);
   double profit = HistoryDealGetDouble(trans.deal, DEAL_PROFIT) +
                   HistoryDealGetDouble(trans.deal, DEAL_SWAP) +
                   HistoryDealGetDouble(trans.deal, DEAL_COMMISSION);
   string resultValue = "draw";
   if(reason == DEAL_REASON_TP)
      resultValue = "win";
   else if(reason == DEAL_REASON_SL)
      resultValue = "loss";
   else if(profit > 0.0)
      resultValue = "win";
   else if(profit < 0.0)
      resultValue = "loss";

   datetime dealTs = (datetime)HistoryDealGetInteger(trans.deal, DEAL_TIME);
   _ApplyResultToScalperScores(resultValue, dealTs);

   int oldSgLevel = mgmtLevel;
   int oldSgHand = mgmtHand;
   int tpPoints = 0;
   int slPoints = 0;
   bool atrTpApplied = false;
   bool atrSlApplied = false;
   long stopsLevelLong = 0;
   SymbolInfoInteger(_Symbol, SYMBOL_TRADE_STOPS_LEVEL, stopsLevelLong);
   int minStopPoints = (int)MathMax(0, stopsLevelLong);
   int atrShift = (g_Bars > 1 ? 1 : 0);
   _ResolveScalperRiskPoints(atrShift, minStopPoints, tpPoints, slPoints, atrTpApplied, atrSlApplied);
   double fallbackLots = _PreviewBaseScalperLots(tpPoints, slPoints);
   double closedLots = mgmtLots;
   if(closedLots <= 0.0)
      closedLots = HistoryDealGetDouble(trans.deal, DEAL_VOLUME);
   ENUM_DEAL_TYPE dealType = (ENUM_DEAL_TYPE)HistoryDealGetInteger(trans.deal, DEAL_TYPE);
   string signalDirFallback = (dealType == DEAL_TYPE_SELL ? "call" : "put");
   string signalDir = _ExtractScalperSignalDirection(comment, signalDirFallback);

   if(hasMgmtTracked)
      _AddScalperMgmtLevelSessionPnL(mgmtLevel, profit);

   if(_ScalperMgmtEnabled())
   {
      g_scalperMgmtLevel = mgmtLevel;
      g_scalperMgmtHand = mgmtHand;
      if(hasMgmtTracked)
      {
         _RegisterScalperMgmtLevelCount(MathMax(0, mgmtLevel - 1));
         _AdvanceScalperMgmtFromClosedTrade(resultValue, mgmtStakeMoney, mgmtProfitMoney, closedLots);
      }
      else
         _ResetScalperMgmtCycle();

      _NotifyWhatsappOrderClosed(signalDir,
                                 resultValue,
                                 (long)reason,
                                 profit,
                                 closedLots,
                                 oldSgLevel,
                                 oldSgHand,
                                 g_scalperMgmtLevel,
                                 g_scalperMgmtHand,
                                 g_scalperMgmtNextLots,
                                 fallbackLots,
                                 tpPoints,
                                 slPoints);
      _NotifyWhatsappMgmtAdvanced(oldSgLevel,
                                  oldSgHand,
                                  g_scalperMgmtLevel,
                                  g_scalperMgmtHand,
                                  resultValue,
                                  g_scalperMgmtNextLots,
                                  fallbackLots);
   }
   else if(InpEnableWhatsappNotify && InpWhatsappNotifyOnClose)
   {
      _NotifyWhatsappOrderClosed(signalDir,
                                 resultValue,
                                 (long)reason,
                                 profit,
                                 closedLots,
                                 1,
                                 1,
                                 1,
                                 1,
                                 0.0,
                                 fallbackLots,
                                 tpPoints,
                                 slPoints);
   }
   if(InpEnableLog)
      Print("Scalper fechado: sym=", _Symbol,
            " result=", resultValue,
            " profit=", DoubleToString(profit, 2),
            " reason=", IntegerToString((int)reason),
            " sg_level=", IntegerToString(g_scalperMgmtLevel),
            " sg_hand=", IntegerToString(g_scalperMgmtHand),
            " sg_next_lot=", DoubleToString(g_scalperMgmtNextLots, 2));
   _RefreshChartUi();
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

   long periodSec = PeriodSeconds(_Period);
   if(periodSec <= 0) periodSec = 60;
   datetime galeBarTime = (datetime)((long)g_pendingEntryBarTime + periodSec);
   if(galeBarTime <= 0) return;

   int galeShift = iBarShift(_Symbol, _Period, galeBarTime, true);
   double galeEntry = 0.0;
   if(galeShift >= 0)
      galeEntry = iOpen(_Symbol, _Period, galeShift);
   if(galeEntry <= 0.0)
      galeEntry = iClose(_Symbol, _Period, iBarShift(_Symbol, _Period, g_pendingEntryBarTime, true));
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

   if(InpEnableLog)
      Print("Gale virtual 1 agendado: ", _Symbol, " ",
            (g_galePendingIsCall ? "call" : "put"),
            " signal_key=", g_galePendingSignalKey,
            " gale_bar=", TimeToString(galeBarTime, TIME_DATE|TIME_MINUTES),
            " entry=", DoubleToString(galeEntry, _Digits));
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

   double tol = MathMax(0, InpResultTolerancePoints) * g_Point;
   double diff = (g_pendingIsCall ? (closePrice - entryPrice) : (entryPrice - closePrice));
   string resultValue = "draw";
   if(diff > tol) resultValue = "win";
   else if(diff < -tol) resultValue = "loss";

   double profitEstimate = diff / g_Point;
   _SendCloudSignalResult(_Symbol,
      (g_pendingIsCall ? "call" : "put"),
      g_pendingSignalTf,
      g_pendingSignalTs,
      g_pendingSignalKey,
      resultValue,
      profitEstimate,
      closePrice,
      TimeCurrent(),
      g_pendingFonte);

   if(InpEnableLog)
      Print("Virtual pending fechado: ", _Symbol, " ", (g_pendingIsCall ? "call" : "put"), " result=", resultValue,
            " entry=", DoubleToString(entryPrice, _Digits), " close=", DoubleToString(closePrice, _Digits));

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

   double tol = MathMax(0, InpResultTolerancePoints) * g_Point;
   double diff = (g_galePendingIsCall ? (closePrice - entryPrice) : (entryPrice - closePrice));
   string resultValue = "draw";
   if(diff > tol) resultValue = "win";
   else if(diff < -tol) resultValue = "loss";

   double profitEstimate = diff / g_Point;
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

   if(InpEnableLog)
      Print("Gale virtual ", galeLevel, " fechado: ", _Symbol, " ",
            (g_galePendingIsCall ? "call" : "put"),
            " result=", resultValue,
            (winOnGale ? " [WIN NO GALE]" : ""),
            " entry=", DoubleToString(entryPrice, _Digits),
            " close=", DoubleToString(closePrice, _Digits),
            " signal_key=", g_galePendingSignalKey);

   _ClearGalePending();
   _RefreshChartUi();
}

bool _SendCloudExecuteSignal(string symbol, string direction, string timeframe, double bandPrice, string levelId, datetime signalTs, string signalKey, string pattern, datetime touchBarTime)
{
   string sym = _NormalizeSymbol(symbol);
   string dir = _NormalizeDirection(direction);
   string tf = _NormalizeTf(timeframe);
   string fonte = _ResolveSignalFonte("");
   if(StringLen(tf) == 0) tf = _GetTimeframeString();
   if(dir == "unknown") return(false);
   if(!InpEnviarSinalPainel)
   {
      if(InpEnableLog)
         Print("Envio ao painel desativado. Sinal local mantido. signal_key=", signalKey);
      return(true);
   }
   if(MQLInfoInteger(MQL_TESTER) != 0)
   {
      if(InpEnableLog)
         Print("Tester: envio de sinal ao servidor ignorado. signal_key=", signalKey);
      return(true);
   }

   string json = "{";
   if(StringLen(_Trim(InpRobotId)) > 0)
      json += "\"robot_id\":\"" + InpRobotId + "\",";
   json += "\"symbol\":\"" + sym + "\"";
   json += ",\"direction\":\"" + dir + "\"";
   json += ",\"timeframe\":\"" + tf + "\"";
   json += ",\"timestamp\":" + IntegerToString((int)signalTs);
   json += ",\"action\":\"execute\"";
   json += ",\"fonte\":\"" + fonte + "\"";
   json += ",\"source\":\"metatrader\"";
   json += ",\"event\":\"signal\"";
   json += ",\"signal_key\":\"" + signalKey + "\"";
   if(bandPrice > 0.0)
      json += ",\"level_price\":" + DoubleToString(bandPrice, _Digits);
   if(StringLen(levelId) > 0)
      json += ",\"level_id\":\"" + levelId + "\"";
   if(StringLen(pattern) > 0)
      json += ",\"pattern\":\"" + pattern + "\"";
   if(touchBarTime > 0)
      json += ",\"touch_bar_ts\":" + IntegerToString((int)touchBarTime);
   json += ",\"level_disarmed\":true";
   json += "}";

   string response = "";
   int status = 0;
   bool ok = _PostSignalJson(json, "Sinal", response, status);
   if(ok)
   {
      Print("Sinal enviado (", sym, " ", dir, ") fonte=", fonte, " signal_key=", signalKey, " pattern=", pattern);
      _NotifySignal(sym, dir, tf);
   }
   return(ok);
}

bool _SendCloudSignalResult(string symbol, string direction, string timeframe, datetime signalTs, string signalKey, string resultValue, double profitEstimate, double closePrice, datetime resolvedTs, string fonte, bool isGale = false, int galeLevel = 0, bool winOnGale = false)
{
   string sym = _NormalizeSymbol(symbol);
   string dir = _NormalizeDirection(direction);
   string tf = _NormalizeTf(timeframe);
   if(StringLen(tf) == 0) tf = _GetTimeframeString();
   string resultNorm = _ToLower(_Trim(resultValue));
   if(resultNorm != "win" && resultNorm != "loss" && resultNorm != "draw" && resultNorm != "unknown")
      resultNorm = "unknown";
   if(StringLen(signalKey) == 0 || signalTs <= 0) return(false);

   int galeLvl = (isGale ? MathMax(1, galeLevel) : 0);
   bool winGale = (isGale && winOnGale && resultNorm == "win");
   if(_WasSignalResultSent(signalKey, resultNorm, galeLvl)) return(true);
   if(!InpEnviarSinalPainel)
   {
      _MarkSignalResultSent(signalKey, resultNorm, resolvedTs, galeLvl);
      if(InpEnableLog)
         Print("Envio ao painel desativado. Resultado local mantido. signal_key=", signalKey, " result=", resultNorm,
               (isGale ? " gale=1" : ""));
      return(true);
   }
   if(MQLInfoInteger(MQL_TESTER) != 0)
   {
      _MarkSignalResultSent(signalKey, resultNorm, resolvedTs, galeLvl);
      if(InpEnableLog)
         Print("Tester: envio de resultado ao servidor ignorado. signal_key=", signalKey, " result=", resultNorm,
               (isGale ? " gale=1" : ""));
      return(true);
   }

   string resultLabel = "DRAW";
   if(resultNorm == "win")
      resultLabel = (winGale ? ("WIN (Gale " + IntegerToString(galeLvl) + ")") : "WIN");
   else if(resultNorm == "loss")
      resultLabel = (isGale ? ("LOSS (Gale " + IntegerToString(galeLvl) + ")") : "LOSS");
   else if(resultNorm == "unknown")
      resultLabel = "UNKNOWN";

   string json = "{";
   if(StringLen(_Trim(InpRobotId)) > 0)
      json += "\"robot_id\":\"" + InpRobotId + "\",";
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
   json += ",\"close_price\":" + DoubleToString(closePrice, _Digits);
   json += ",\"resolved_ts\":" + IntegerToString((int)resolvedTs);
   json += ",\"fonte\":\"" + _ResolveSignalFonte(fonte) + "\"";
   json += ",\"source\":\"metatrader\"";
   if(isGale)
   {
      json += ",\"is_gale\":true";
      json += ",\"gale_level\":" + IntegerToString(galeLvl);
      json += ",\"gale_step\":" + IntegerToString(galeLvl);
      json += ",\"result_stage\":\"gale\"";
      json += ",\"win_on_gale\":" + (winGale ? "true" : "false");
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
   bool ok = _PostSignalJson(json, (isGale ? "Resultado Gale" : "Resultado"), response, status);
   if(ok)
   {
      _MarkSignalResultSent(signalKey, resultNorm, resolvedTs, galeLvl);
      Print("Resultado enviado signal_key=", signalKey, " result=", resultNorm,
            (isGale ? (winGale ? " [WIN NO GALE]" : " [GALE]") : ""));
   }
   return(ok);
}

bool _PostSignalJson(string json, string requestLabel, string &responseText, int &statusCode)
{
   char data[];
   char result[];
   string result_headers;

   int len = StringLen(json);
   ArrayResize(data, len);
   for(int i=0; i<len; i++) data[i] = (char)StringGetCharacter(json, i);

   string headers = "Content-Type: application/json\r\n";
   headers += "Accept: application/json\r\n";
   headers += "Authorization: Bearer " + InpBearerToken + "\r\n";
   if(StringLen(_Trim(InpRobotId)) > 0)
      headers += "X-Robot-Id: " + InpRobotId + "\r\n";
   headers += "X-Client: mt4-bollinger-candles-bridge\r\n";

   if(InpVerboseSignals) Print(requestLabel, " HTTP req: url=", InpApiUrl, " json=", json);
   ResetLastError();
   statusCode = WebRequest("POST", InpApiUrl, headers, 3000, data, result, result_headers);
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
      if(InpVerboseSignals) Print(requestLabel, " HTTP OK ", statusCode, " resp: ", responseText);
      return(true);
   }

   Print(requestLabel, " HTTP FAIL ", statusCode, ". Resposta: ", responseText);
   return(false);
}

void _NotifySignal(string symbol, string direction, string timeframe)
{
   string dirUp = _ToUpper(_Trim(direction));
   double price = _EntryPriceForDirection(direction);
   string msg = "SINAL " + dirUp + " " + symbol + " " + timeframe + " preco=" + DoubleToString(price, _Digits);
   if(InpEnableSignalAlert)
      Alert(msg);
   if(InpEnableSignalSound)
   {
      string snd = _Trim(InpSignalSoundFile);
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

string _Trim(string s)
{
   StringTrimLeft(s);
   StringTrimRight(s);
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
   int len = StringLen(t);
   if(len > 2 && StringSubstr(t, len - 2, 2) == "XX")
      t = StringSubstr(t, 0, len - 2);
   len = StringLen(t);
   if(len > 6 && StringSubstr(t, len - 1, 1) == "C")
      t = StringSubstr(t, 0, len - 1);
   return(t);
}

string _NormalizeDirection(string direction)
{
   string d = _ToUpper(_Trim(direction));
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

string _ResolveScalperTradeDirection(string direction)
{
   string dir = _NormalizeDirection(direction);
   if(!InpScalperInvertDirection) return(dir);
   if(dir == "call") return("put");
   if(dir == "put") return("call");
   return(dir);
}

string _ResolveSignalFonte(string fonteOverride)
{
   string fonte = _Trim(fonteOverride);
   if(StringLen(fonte) == 0) fonte = _Trim(InpSignalFonte);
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
   string seed = sym + "|" + dir + "|" + tf + "|" + IntegerToString((int)signalTs) + "|" + levelId + "|" + IntegerToString(levelIndex) + "|" + DoubleToString(levelPrice, _Digits);
   return("sig_" + sym + "_" + dir + "_" + tf + "_" + IntegerToString((int)signalTs) + "_" + _SignalHashSuffix(seed));
}

string _SignalResultSentKey(string signalKey, string result, int galeLevel = 0)
{
   string safeSignalKey = "";
   for(int i=0; i<StringLen(signalKey); i++)
   {
      int c = StringGetCharacter(signalKey, i);
      bool ok = ((c >= 48 && c <= 57) || (c >= 65 && c <= 90) || (c >= 97 && c <= 122) || c == 95);
      safeSignalKey += (ok ? StringSubstr(signalKey, i, 1) : "_");
   }
   if(StringLen(safeSignalKey) == 0) safeSignalKey = "empty";
   string rid = _Trim(InpRobotId);
   if(StringLen(rid) == 0) rid = "robot";
   string key = "GC_SIG_RESULT_" + rid + "_" + safeSignalKey + "_" + _ToUpper(result);
   if(galeLevel > 0)
      key += "_G" + IntegerToString(galeLevel);
   return(key);
}

bool _WasSignalResultSent(string signalKey, string result, int galeLevel = 0)
{
   string k = _SignalResultSentKey(signalKey, result, galeLevel);
   return(GlobalVariableCheck(k) && GlobalVariableGet(k) > 0.0);
}

void _MarkSignalResultSent(string signalKey, string result, datetime at, int galeLevel = 0)
{
   GlobalVariableSet(_SignalResultSentKey(signalKey, result, galeLevel), (double)at);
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
   string t = _ToUpper(_Trim(tf));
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
