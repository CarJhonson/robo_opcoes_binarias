#property strict
#property version   "1.00"
#property description "Versao MT4 do Quadrante M5/M1 Stats EA"

#define QD_REGIME_LATERAL   0
#define QD_REGIME_UPTREND   1
#define QD_REGIME_DOWNTREND -1

enum ENUM_DOJI_HANDLING
  {
   DOJI_IGNORE=0,
   DOJI_COUNT_AS_LOSS=1
  };

input int               InpCandlesCount=10;
input ENUM_DOJI_HANDLING InpDojiHandling=DOJI_IGNORE;
input int               InpRefreshSeconds=2;
input int               InpSignalLeadSeconds=20;
input string            InpObjectPrefix="QUADRANTE_";
input string            InpApiUrl="https://gcsoftwares.com/api/signals";
input string            InpRobotId="demo";
input string            InpBearerToken="wcClv0vHJmGSXTuDBJOAJXMj7EKg0lDP9kVwKzu9KUAGp4o3IyjBGhXjWgGG66oC";
input bool              InpEnviarSinalPainel=true;
input bool              InpEnableSkipUntilLossCycle=false;
input bool              InpEnableRecentAcceptanceFilter=false;
input double            InpRecentAcceptancePercent=60.0;
input bool              InpEnableTrendFilter=false;
input int               InpTrendMAPeriod=20;
input int               InpTrendLookbackBars=20;
input int               InpTrendMinAlignedBars=14;
input double            InpTrendSlopeMinPoints=10.0;
input string            InpSignalFonte="teste";
input int               InpHttpTimeoutMs=8000;
input int               InpHttpRetries=2;
input int               InpHttpRetryDelayMs=250;
input int               InpSorosGaleLevels=10;
input double            InpSorosGaleInitialStake=5.0;
input double            InpSorosGalePayoutPercent=85.0;
input bool              InpSaveBacktestReportTxt=true;
input bool              InpKeepTesterUIOnFinish=true;

#define Q_SKIP_WAIT_LOSS 0
#define Q_SKIP_SEND_NEXT 1

datetime g_lastSentM5OpenTime=0;
datetime g_pendingM5OpenTime=0;
string g_pendingSignalKey="";
int g_pendingSignalTs=0;
string g_pendingSignalDir="";
string g_pendingSignalSymbol="";
bool g_skipUntilLossEnabled=false;
bool g_recentAcceptanceEnabled=false;
int g_skipCycleState=Q_SKIP_WAIT_LOSS;
datetime g_skipVirtualPendingM5OpenTime=0;
string g_skipVirtualPendingDir="";
string g_skipLastResult="";
bool g_skipLastSent=false;
double g_lastRecentAcceptanceHitRate=0.0;
int g_lastRecentAcceptanceSignals=0;
bool g_lastRecentAcceptancePassed=true;
bool g_trendFilterEnabled=false;
int g_lastTrendRegime=QD_REGIME_LATERAL;
int g_lastTrendAlignedBars=0;
double g_lastTrendSlopePoints=0.0;
bool g_lastTrendPassed=true;
bool g_lastTrendPreviewAvailable=false;
bool g_backtestReportPathLogged=false;
int g_testerSummaryM5Bars=-1;
datetime g_testerStartTime=0;
datetime g_testerSummaryAnchorTime=0;
int g_testerCycleWins=0;
int g_testerCycleLosses=0;
int g_testerMaxLevelReached=1;
double g_testerSessionProfit=0.0;
double g_testerMinSessionProfit=0.0;
double g_testerSuggestedBankroll=0.0;
datetime g_lastPulseM1OpenTime=0;
datetime g_lastHeartbeatPrintTime=0;
datetime g_quadranteOpenTimes[];
int g_quadranteBarsCount=0;

int GetCandlesCount()
  {
   return (InpCandlesCount<1 ? 1 : InpCandlesCount);
  }

int GetSignalLeadSeconds()
  {
   int lead=(InpSignalLeadSeconds<0 ? 0 : InpSignalLeadSeconds);
   int max_lead=4*PeriodSeconds(PERIOD_M1)-1;
   if(lead>max_lead) lead=max_lead;
   return lead;
  }

string GetTimeframeLabel()
  {
   if(_Period==PERIOD_M1) return "M1";
   if(_Period==PERIOD_M2) return "M2";
   if(_Period==PERIOD_M3) return "M3";
   if(_Period==PERIOD_M4) return "M4";
   if(_Period==PERIOD_M5) return "M5";
   if(_Period==PERIOD_M6) return "M6";
   if(_Period==PERIOD_M10) return "M10";
   if(_Period==PERIOD_M12) return "M12";
   if(_Period==PERIOD_M15) return "M15";
   if(_Period==PERIOD_M20) return "M20";
   if(_Period==PERIOD_M30) return "M30";
   if(_Period==PERIOD_H1) return "H1";
   if(_Period==PERIOD_H2) return "H2";
   if(_Period==PERIOD_H3) return "H3";
   if(_Period==PERIOD_H4) return "H4";
   if(_Period==PERIOD_H6) return "H6";
   if(_Period==PERIOD_H8) return "H8";
   if(_Period==PERIOD_H12) return "H12";
   if(_Period==PERIOD_D1) return "D1";
   if(_Period==PERIOD_W1) return "W1";
   if(_Period==PERIOD_MN1) return "MN1";
   return IntegerToString(_Period);
  }

bool IsBacktestMode()
  {
   return IsTesting();
  }

bool IsOfflineChartMode()
  {
   return (ChartGetInteger(0,CHART_IS_OFFLINE,0)!=0);
  }

bool IsQuadranteStartTime(const datetime bar_time)
  {
   if(bar_time<=0) return false;
   MqlDateTime parts;
   TimeToStruct(bar_time,parts);
   return ((parts.min%5)==0);
  }

void RefreshQuadranteCache()
  {
   ArrayResize(g_quadranteOpenTimes,0);
   g_quadranteBarsCount=0;

   const int total_m1_bars=iBars(_Symbol,PERIOD_M1);
   if(total_m1_bars<=0) return;

   for(int shift=0; shift<total_m1_bars; shift++)
     {
      datetime bar_time=iTime(_Symbol,PERIOD_M1,shift);
      if(bar_time<=0) break;
      if(!IsQuadranteStartTime(bar_time)) continue;

      int next_idx=ArraySize(g_quadranteOpenTimes);
      ArrayResize(g_quadranteOpenTimes,next_idx+1);
      g_quadranteOpenTimes[next_idx]=bar_time;
     }

   g_quadranteBarsCount=ArraySize(g_quadranteOpenTimes);
  }

int GetQuadranteBarsCount()
  {
   return g_quadranteBarsCount;
  }

datetime GetQuadranteOpenByIndex(const int index)
  {
   if(index<0 || index>=g_quadranteBarsCount) return 0;
   return g_quadranteOpenTimes[index];
  }

bool ShouldWriteBacktestReport()
  {
   return (IsBacktestMode() && InpSaveBacktestReportTxt);
  }

string BacktestReportSafeName(string value)
  {
   string out=value;
   StringReplace(out,"/","_");
   StringReplace(out,"\\","_");
   StringReplace(out,":","_");
   StringReplace(out,"*","_");
   StringReplace(out,"?","_");
   StringReplace(out,"\"","_");
   StringReplace(out,"<","_");
   StringReplace(out,">","_");
   StringReplace(out,"|","_");
   StringReplace(out," ","_");
   return out;
  }

string BacktestReportFileName()
  {
   string sym=BacktestReportSafeName(_Symbol);
   string tf=BacktestReportSafeName(GetTimeframeLabel());
   string started=BacktestReportSafeName(TimeToString(TimeCurrent(),TIME_DATE));
   return "quadrante_backtest_mt5_"+sym+"_"+tf+"_"+started+".txt";
  }

string HitRateText(const int wins,const int losses)
  {
   int decided=wins+losses;
   if(decided<=0) return "0.0%";
   return DoubleToString((double)wins*100.0/(double)decided,1)+"%";
  }

string FormatMoneyBr(const double value)
  {
   string raw=DoubleToString(MathAbs(value),2);
   int dot_pos=StringFind(raw,".");
   string int_part=raw;
   string dec_part="00";
   if(dot_pos>=0)
     {
      int_part=StringSubstr(raw,0,dot_pos);
      dec_part=StringSubstr(raw,dot_pos+1);
     }

   string grouped="";
   int count=0;
   for(int i=StringLen(int_part)-1;i>=0;i--)
     {
      grouped=StringSubstr(int_part,i,1)+grouped;
      count++;
      if(count==3 && i>0)
        {
         grouped="."+grouped;
         count=0;
        }
     }

   return (value<0.0 ? "-R$ " : "R$ ")+grouped+","+dec_part;
  }

string SkipCycleStateLabel(const int st)
  {
   if(st==Q_SKIP_SEND_NEXT) return "LIBERAR PROXIMO";
   return "AGUARDANDO LOSS";
  }

string UpperText(string text)
  {
   StringToUpper(text);
   return text;
  }

int SkipCycleNextStateFromResult(const string result_norm)
  {
   string norm=TrimText(result_norm);
   StringToLower(norm);
   if(norm=="loss") return Q_SKIP_SEND_NEXT;
   return Q_SKIP_WAIT_LOSS;
  }

void ClearRealPendingSignal()
  {
   g_pendingM5OpenTime=0;
   g_pendingSignalKey="";
   g_pendingSignalTs=0;
   g_pendingSignalDir="";
   g_pendingSignalSymbol="";
  }

void ClearSkipVirtualPending()
  {
   g_skipVirtualPendingM5OpenTime=0;
   g_skipVirtualPendingDir="";
  }

void ResetSkipCycle()
  {
   g_skipCycleState=Q_SKIP_WAIT_LOSS;
   g_skipLastResult="";
   g_skipLastSent=false;
   ClearSkipVirtualPending();
  }

string SkipCycleStatusText()
  {
   if(!g_skipUntilLossEnabled) return "Pular 1 Loss: OFF";
   string status="Pular 1 Loss: ON | "+SkipCycleStateLabel(g_skipCycleState);
   if(g_skipVirtualPendingM5OpenTime>0) status+=" | avaliando virtual";
   else if(g_pendingM5OpenTime>0) status+=" | avaliando real";
   if(StringLen(g_skipLastResult)>0)
      status+=" | ultimo="+g_skipLastResult+(g_skipLastSent ? " real" : " virtual");
   return status;
  }

string RecentAcceptanceStatusText()
  {
   string status="Aceitacao recente: ";
   if(!g_recentAcceptanceEnabled) return status+"OFF";

   string pass_text=(g_lastRecentAcceptancePassed ? "LIBERADO" : "BLOQUEADO");
   return status+
          "ON | min="+DoubleToString(InpRecentAcceptancePercent,1)+"% | ult="+DoubleToString(g_lastRecentAcceptanceHitRate,1)+
          "% | sinais="+IntegerToString(g_lastRecentAcceptanceSignals)+" | "+pass_text;
  }

string MarketRegimeLabel(const int regime)
  {
   if(regime==QD_REGIME_UPTREND) return "TENDENCIA ALTA";
   if(regime==QD_REGIME_DOWNTREND) return "TENDENCIA BAIXA";
   return "LATERAL";
  }

string TrendFilterStatusText()
  {
   string status="Filtro regime: ";
   if(!g_trendFilterEnabled) return status+"OFF";
   if(!g_lastTrendPreviewAvailable)
      return status+"ON | sem preview";
   return status+
          "ON | "+MarketRegimeLabel(g_lastTrendRegime)+
          " | alinhadas="+IntegerToString(g_lastTrendAlignedBars)+
          " | slope="+DoubleToString(g_lastTrendSlopePoints,1)+" pts"+
          " | "+(g_lastTrendPassed ? "LIBERADO" : "BLOQUEADO");
  }

bool GetTrendMaValue(const int shift,double &value)
  {
   value=0.0;
   value=iMA(_Symbol,PERIOD_M1,MathMax(2,InpTrendMAPeriod),0,MODE_EMA,PRICE_CLOSE,shift);
   return (value!=EMPTY_VALUE && value!=0.0);
  }

bool GetGuideSignForM5(const datetime m5_open_time,int &guide_sign)
  {
   guide_sign=0;
   const int guide_shift=iBarShift(_Symbol,PERIOD_M1,m5_open_time,true);
   if(guide_shift<1) return false;

   MqlRates guide;
   if(!GetM1CandleByShift(guide_shift,guide)) return false;

   guide_sign=SignFromCandle(guide.open,guide.close);
   return (guide_sign!=0);
  }

bool DetectMarketRegime(const datetime entry_bar_time,int &regime,int &aligned_bars,double &slope_points)
  {
   regime=QD_REGIME_LATERAL;
   aligned_bars=0;
   slope_points=0.0;

   int lookback=MathMax(5,InpTrendLookbackBars);
   int min_aligned=MathMax(1,MathMin(lookback,InpTrendMinAlignedBars));
   int entry_shift=iBarShift(_Symbol,PERIOD_M1,entry_bar_time,false);
   if(entry_shift<0) return false;

   double ma_recent=0.0;
   double ma_old=0.0;
   if(!GetTrendMaValue(entry_shift+1,ma_recent)) return false;
   if(!GetTrendMaValue(entry_shift+lookback,ma_old)) return false;

   int bull_aligned=0;
   int bear_aligned=0;
   for(int i=1;i<=lookback;i++)
     {
      int shift=entry_shift+i;
      double close_value=iClose(_Symbol,PERIOD_M1,shift);
      double ma_value=0.0;
      if(close_value<=0.0 || !GetTrendMaValue(shift,ma_value)) return false;

      if(close_value>ma_value) bull_aligned++;
      else if(close_value<ma_value) bear_aligned++;
     }

   slope_points=(ma_recent-ma_old)/Point;
   if(ma_recent>ma_old && bull_aligned>=min_aligned && slope_points>=InpTrendSlopeMinPoints)
     {
      regime=QD_REGIME_UPTREND;
      aligned_bars=bull_aligned;
      return true;
     }
   if(ma_recent<ma_old && bear_aligned>=min_aligned && slope_points<=-InpTrendSlopeMinPoints)
     {
      regime=QD_REGIME_DOWNTREND;
      aligned_bars=bear_aligned;
      return true;
     }

   aligned_bars=MathMax(bull_aligned,bear_aligned);
   regime=QD_REGIME_LATERAL;
   return true;
  }

bool TrendFilterPasses(const datetime entry_bar_time,const int direction,int &regime,int &aligned_bars,double &slope_points)
  {
   regime=QD_REGIME_LATERAL;
   aligned_bars=0;
   slope_points=0.0;
   if(!g_trendFilterEnabled) return true;
   if(!DetectMarketRegime(entry_bar_time,regime,aligned_bars,slope_points)) return false;
   if(regime==QD_REGIME_LATERAL) return true;
   if(regime==QD_REGIME_UPTREND) return (direction>0);
   if(regime==QD_REGIME_DOWNTREND) return (direction<0);
   return true;
  }

bool PassesTrendFilterForM5(const datetime m5_open_time,int &regime,int &aligned_bars,double &slope_points,bool &passed)
  {
   regime=QD_REGIME_LATERAL;
   aligned_bars=0;
   slope_points=0.0;
   passed=true;
   if(!g_trendFilterEnabled) return true;

   int guide_sign=0;
   if(!GetGuideSignForM5(m5_open_time,guide_sign))
     {
      passed=false;
      return false;
     }

   datetime entry_time=m5_open_time+(datetime)(4*PeriodSeconds(PERIOD_M1));
   passed=TrendFilterPasses(entry_time,guide_sign,regime,aligned_bars,slope_points);
   return true;
  }

void RefreshTrendFilterPreview()
  {
   g_lastTrendRegime=QD_REGIME_LATERAL;
   g_lastTrendAlignedBars=0;
   g_lastTrendSlopePoints=0.0;
   g_lastTrendPassed=true;
   g_lastTrendPreviewAvailable=false;
   if(!g_trendFilterEnabled) return;

   datetime m5_open=GetQuadranteOpenByIndex(0);
   if(m5_open<=0) return;

   bool passed=true;
   int regime=QD_REGIME_LATERAL;
   int aligned_bars=0;
   double slope_points=0.0;
   if(!PassesTrendFilterForM5(m5_open,regime,aligned_bars,slope_points,passed)) return;

   g_lastTrendRegime=regime;
   g_lastTrendAlignedBars=aligned_bars;
   g_lastTrendSlopePoints=slope_points;
   g_lastTrendPassed=passed;
   g_lastTrendPreviewAvailable=true;
  }

bool CalcRecentAcceptanceStats(const int lookback_candles,int &signals,int &gains,int &losses,double &hitrate)
  {
   signals=0;
   gains=0;
   losses=0;
   hitrate=0.0;

   int lookback=(lookback_candles<1 ? 1 : lookback_candles);
   for(int shift=1;shift<=lookback;shift++)
     {
      datetime m5_open=GetQuadranteOpenByIndex(shift);
      if(m5_open<=0) break;

      int guide_sign=0;
      int target_sign=0;
      string result_text="";
      color result_color=clrSilver;
      if(!CalcSignalOutcome(m5_open,guide_sign,target_sign,result_text,result_color)) continue;

      bool trend_passed=true;
      int regime=QD_REGIME_LATERAL;
      int aligned_bars=0;
      double slope_points=0.0;
      if(!PassesTrendFilterForM5(m5_open,regime,aligned_bars,slope_points,trend_passed) || !trend_passed) continue;

      if(result_text=="WIN")
        {
         signals++;
         gains++;
        }
      else if(result_text=="LOSS")
        {
         signals++;
         losses++;
        }
     }

   if(signals>0) hitrate=(double)gains*100.0/(double)signals;
   return (signals>0);
  }

bool PassesRecentAcceptanceFilter()
  {
   g_lastRecentAcceptanceHitRate=0.0;
   g_lastRecentAcceptanceSignals=0;
   g_lastRecentAcceptancePassed=true;
   if(!g_recentAcceptanceEnabled) return true;

   int signals=0;
   int gains=0;
   int losses=0;
   double hitrate=0.0;
   bool has_stats=CalcRecentAcceptanceStats((InpSorosGaleLevels<1 ? 1 : InpSorosGaleLevels),signals,gains,losses,hitrate);
   g_lastRecentAcceptanceSignals=signals;
   g_lastRecentAcceptanceHitRate=hitrate;

   if(!has_stats)
     {
      g_lastRecentAcceptancePassed=false;
      return false;
     }

   g_lastRecentAcceptancePassed=(hitrate+0.0000001>=InpRecentAcceptancePercent);
   return g_lastRecentAcceptancePassed;
  }

void RefreshRecentAcceptancePreview()
  {
   g_lastRecentAcceptanceHitRate=0.0;
   g_lastRecentAcceptanceSignals=0;
   g_lastRecentAcceptancePassed=true;
   if(!g_recentAcceptanceEnabled) return;

   int signals=0;
   int gains=0;
   int losses=0;
   double hitrate=0.0;
   bool has_stats=CalcRecentAcceptanceStats((InpSorosGaleLevels<1 ? 1 : InpSorosGaleLevels),signals,gains,losses,hitrate);
   g_lastRecentAcceptanceSignals=signals;
   g_lastRecentAcceptanceHitRate=hitrate;
   g_lastRecentAcceptancePassed=(has_stats && (hitrate+0.0000001>=InpRecentAcceptancePercent));
  }

void SetPanelButton(const string name,const string text,const int x,const int y,const int width,const int height,const color bg_color,const color text_color)
  {
   if(ObjectFind(0,name)<0) ObjectCreate(0,name,OBJ_BUTTON,0,0,0);
   ObjectSetInteger(0,name,OBJPROP_CORNER,CORNER_LEFT_UPPER);
   ObjectSetInteger(0,name,OBJPROP_XDISTANCE,x);
   ObjectSetInteger(0,name,OBJPROP_YDISTANCE,y);
   ObjectSetInteger(0,name,OBJPROP_XSIZE,width);
   ObjectSetInteger(0,name,OBJPROP_YSIZE,height);
   ObjectSetInteger(0,name,OBJPROP_BGCOLOR,bg_color);
   ObjectSetInteger(0,name,OBJPROP_COLOR,text_color);
   ObjectSetInteger(0,name,OBJPROP_BORDER_COLOR,clrDimGray);
   ObjectSetInteger(0,name,OBJPROP_FONTSIZE,10);
   ObjectSetString(0,name,OBJPROP_FONT,"Arial Bold");
   ObjectSetString(0,name,OBJPROP_TEXT,text);
   ObjectSetInteger(0,name,OBJPROP_SELECTABLE,false);
   ObjectSetInteger(0,name,OBJPROP_SELECTED,false);
   ObjectSetInteger(0,name,OBJPROP_HIDDEN,true);
   ObjectSetInteger(0,name,OBJPROP_STATE,false);
  }

bool BuildSignalMetadata(const datetime m5_open_time,const datetime signal_ts,string &dir,string &sym,int &ts,string &signal_key,string &fonte)
  {
   const int guide_shift=iBarShift(_Symbol,PERIOD_M1,m5_open_time,true);
   if(guide_shift<1) return false;

   MqlRates guide;
   if(!GetM1CandleByShift(guide_shift,guide)) return false;

   const int guide_sign=SignFromCandle(guide.open,guide.close);
   if(guide_sign==0) return false;

   dir=(guide_sign>0 ? "call" : "put");
   sym=NormalizeSymbolForPanel(_Symbol);
   if(StringLen(sym)==0) sym=_Symbol;
   ts=(int)signal_ts;
   signal_key=sym+"_"+dir+"_"+IntegerToString(ts);
   fonte=TrimText(InpSignalFonte);
   if(StringLen(fonte)==0) fonte="teste";
   return true;
  }

bool ResolveSignalOutcomeForM5(const datetime m5_open_time,string &result_norm,double &profit_estimate,double &close_price,string &result_text_out)
  {
   result_norm="unknown";
   profit_estimate=0.0;
   close_price=0.0;
   result_text_out="";

   MqlRates target;
   if(!TryGetClosedTargetCandle(m5_open_time,target)) return false;
   close_price=target.close;

   int guide_sign=0;
   int target_sign=0;
   color result_color=clrSilver;
   bool has=CalcSignalOutcome(m5_open_time,guide_sign,target_sign,result_text_out,result_color);
   if(has)
     {
      if(result_text_out=="WIN") result_norm="win";
      else if(result_text_out=="LOSS") result_norm="loss";
      else result_norm="draw";
     }

   if(result_norm=="win") profit_estimate=1.0;
   else if(result_norm=="loss") profit_estimate=-1.0;
   return true;
  }

void BacktestAccumulateBucket(
   string &keys[],
   int &signals[],
   int &wins[],
   int &losses[],
   int &ignored[],
   string bucket_key,
   string result_norm
)
  {
   if(StringLen(bucket_key)==0) return;
   int idx=ArraySize(keys);
   for(int i=0;i<idx;i++)
     {
      if(keys[i]==bucket_key)
        {
         idx=i;
         break;
        }
     }

   if(idx>=ArraySize(keys))
     {
      ArrayResize(keys,idx+1);
      ArrayResize(signals,idx+1);
      ArrayResize(wins,idx+1);
      ArrayResize(losses,idx+1);
      ArrayResize(ignored,idx+1);
      keys[idx]=bucket_key;
      signals[idx]=0;
      wins[idx]=0;
      losses[idx]=0;
      ignored[idx]=0;
     }

   signals[idx]++;
   if(result_norm=="win") wins[idx]++;
   else if(result_norm=="loss") losses[idx]++;
   else ignored[idx]++;
  }

int SignFromCandle(const double open_price,const double close_price)
  {
   if(close_price>open_price) return 1;
   if(close_price<open_price) return -1;
   return 0;
  }

string TrimText(string text)
  {
   string t=text;
   StringTrimLeft(t);
   StringTrimRight(t);
   return t;
  }

string NormalizeSymbolForPanel(string symbol)
  {
   string raw=UpperText(TrimText(symbol));
   string compact="";
   for(int i=0;i<StringLen(raw);i++)
     {
      int ch=StringGetCharacter(raw,i);
      bool is_alpha=(ch>='A' && ch<='Z');
      bool is_digit=(ch>='0' && ch<='9');
      if(is_alpha || is_digit)
         compact+=StringSubstr(raw,i,1);
     }

   string suffixes[3]={"OTCIQO","OTCIQ","OTC"};
   for(int j=0;j<ArraySize(suffixes);j++)
     {
      string suffix=suffixes[j];
      int suffix_len=StringLen(suffix);
      int compact_len=StringLen(compact);
      if(compact_len>suffix_len && StringSubstr(compact,compact_len-suffix_len)==suffix)
        {
         string base=StringSubstr(compact,0,compact_len-suffix_len);
         if(StringLen(base)>0)
            return base+" (OTC)";
        }
     }

   int n=StringLen(compact);
   if(n>6 && StringSubstr(compact,n-1)=="M")
      compact=StringSubstr(compact,0,n-1);
   return compact;
  }

bool PostSignalJson(string json,string &responseText,int &statusCode)
  {
   char data[];
   char result[];
   string result_headers;
   int len=StringLen(json);
   ArrayResize(data,len);
   for(int i=0;i<len;i++) data[i]=(char)StringGetCharacter(json,i);

   string headers="Content-Type: application/json\r\n";
   headers+="Accept: application/json\r\n";
   string token=TrimText(InpBearerToken);
   if(StringLen(token)>0)
      headers+="Authorization: Bearer "+token+"\r\n";
   string rid=TrimText(InpRobotId);
   if(StringLen(rid)>0)
      headers+="X-Robot-Id: "+rid+"\r\n";
   headers+="X-Client: mt5-quadrante-m5-m1\r\n";

   int retries=(InpHttpRetries<0 ? 0 : InpHttpRetries);
   int timeout_ms=(InpHttpTimeoutMs<1000 ? 1000 : InpHttpTimeoutMs);
   int delay_ms=(InpHttpRetryDelayMs<0 ? 0 : InpHttpRetryDelayMs);
   int err=0;
   for(int attempt=0; attempt<=retries; attempt++)
     {
      ResetLastError();
      statusCode=WebRequest("POST",InpApiUrl,headers,timeout_ms,data,result,result_headers);
      responseText=CharArrayToString(result);
      if(statusCode!=-1) break;
      err=GetLastError();
      if(err==4006 && attempt<retries && delay_ms>0) Sleep(delay_ms);
     }
   if(statusCode==-1)
     {
      if(err==4060)
         Print("URL nao autorizada. Adicione 'https://gcsoftwares.com' em Ferramentas -> Opcoes -> Experts -> Permitir WebRequest.");
      else if(err==4006)
         Print("Falha ao enviar WebRequest. Sem conexao (4006). url=",InpApiUrl);
      else
         Print("Falha ao enviar WebRequest. Codigo: ",err," url=",InpApiUrl);
      return false;
     }
   if(statusCode>=200 && statusCode<300) return true;
   Print("HTTP FAIL ",statusCode," url=",InpApiUrl,". Resposta: ",responseText);
   return false;
  }

datetime GetLatestM1BarOpenTime()
  {
   return iTime(_Symbol,PERIOD_M1,0);
  }

bool HasM1BarStarted(const datetime bar_time)
  {
   if(bar_time<=0) return false;
   return (iBarShift(_Symbol,PERIOD_M1,bar_time,true)>=0);
  }

bool IsM1BarClosedOnChart(const datetime bar_time)
  {
   if(bar_time<=0) return false;
   datetime current_open=GetLatestM1BarOpenTime();
   if(current_open<=0) return false;
   return (current_open>bar_time);
  }

bool TryGetClosedTargetCandle(const datetime m5_open_time,MqlRates &target)
  {
   const datetime target_time=m5_open_time+(datetime)(4*PeriodSeconds(PERIOD_M1));
   if(!IsM1BarClosedOnChart(target_time)) return false;
   return GetM1CandleByTime(target_time,target,false);
  }

bool SendPanelSignal(const datetime m5_open_time,const datetime signal_ts)
  {
   string dir="";
   const string tf="M1";
   string sym="";
   int ts=0;
   string signal_key="";
   string fonte="";
   if(!BuildSignalMetadata(m5_open_time,signal_ts,dir,sym,ts,signal_key,fonte))
     {
      Print("Sinal nao enviado: falha ao montar metadados. sym=",_Symbol," ts=",IntegerToString((int)signal_ts));
      return false;
     }

   bool ok=true;
   if(InpEnviarSinalPainel && !IsBacktestMode())
     {
      string json="{";
      string rid=TrimText(InpRobotId);
      if(StringLen(rid)>0)
         json+="\"robot_id\":\""+rid+"\",";
      json+="\"symbol\":\""+sym+"\"";
      json+=",\"direction\":\""+dir+"\"";
      json+=",\"timeframe\":\""+tf+"\"";
      json+=",\"timestamp\":"+IntegerToString(ts);
      json+=",\"action\":\"execute\"";
      json+=",\"fonte\":\""+fonte+"\"";
      json+=",\"source\":\"metatrader\"";
      json+=",\"event\":\"signal\"";
      json+=",\"signal_key\":\""+signal_key+"\"";
      json+="}";

      string response="";
      int status=0;
      ok=PostSignalJson(json,response,status);
     }
   if(!ok) return false;

   g_pendingM5OpenTime=m5_open_time;
   g_pendingSignalKey=signal_key;
   g_pendingSignalTs=ts;
   g_pendingSignalDir=dir;
   g_pendingSignalSymbol=sym;
   Print("Sinal enviado (",_Symbol," ",dir,") fonte=",fonte," signal_key=",signal_key);
   return ok;
  }

bool ProcessRealPendingResult()
  {
   if(g_pendingM5OpenTime<=0 || StringLen(g_pendingSignalKey)==0 || g_pendingSignalTs<=0) return false;
   datetime m5_close=g_pendingM5OpenTime+(datetime)PeriodSeconds(PERIOD_M5);
   datetime current_m1_open=GetLatestM1BarOpenTime();
   if(current_m1_open<=0 || current_m1_open<m5_close) return false;

   string resultNorm="";
   double profit_estimate=0.0;
   double close_price=0.0;
   string result_text="";
   if(!ResolveSignalOutcomeForM5(g_pendingM5OpenTime,resultNorm,profit_estimate,close_price,result_text)) return false;

   if(g_skipUntilLossEnabled)
     {
      g_skipCycleState=SkipCycleNextStateFromResult(resultNorm);
      g_skipLastResult=UpperText(resultNorm);
      g_skipLastSent=true;
     }

   if(!InpEnviarSinalPainel || IsBacktestMode())
     {
      ClearRealPendingSignal();
      return true;
     }

   string fonte=TrimText(InpSignalFonte);
   if(StringLen(fonte)==0) fonte="teste";

   string json="{";
   string rid=TrimText(InpRobotId);
   if(StringLen(rid)>0)
      json+="\"robot_id\":\""+rid+"\",";
   json+="\"symbol\":\""+g_pendingSignalSymbol+"\"";
   json+=",\"direction\":\""+g_pendingSignalDir+"\"";
   json+=",\"timeframe\":\"M1\"";
   json+=",\"timestamp\":"+IntegerToString(g_pendingSignalTs);
   json+=",\"event\":\"signal_result\"";
   json+=",\"signal_key\":\""+g_pendingSignalKey+"\"";
   json+=",\"result\":\""+resultNorm+"\"";
   json+=",\"profit_estimate\":"+DoubleToString(profit_estimate,2);
   json+=",\"close_price\":"+DoubleToString(close_price,_Digits);
   json+=",\"resolved_ts\":"+IntegerToString((int)TimeCurrent());
   json+=",\"fonte\":\""+fonte+"\"";
   json+=",\"source\":\"metatrader\"";
   json+="}";

   string response="";
   int status=0;
   bool ok=PostSignalJson(json,response,status);
   if(ok)
     {
      Print("Resultado virtual enviado signal_key=",g_pendingSignalKey," result=",resultNorm," close=",DoubleToString(close_price,_Digits));
      ClearRealPendingSignal();
     }
   return ok;
  }

bool ProcessSkipVirtualPendingResult()
  {
   if(g_skipVirtualPendingM5OpenTime<=0) return false;
   datetime m5_close=g_skipVirtualPendingM5OpenTime+(datetime)PeriodSeconds(PERIOD_M5);
   datetime current_m1_open=GetLatestM1BarOpenTime();
   if(current_m1_open<=0 || current_m1_open<m5_close) return false;

   string resultNorm="";
   double profit_estimate=0.0;
   double close_price=0.0;
   string result_text="";
   if(!ResolveSignalOutcomeForM5(g_skipVirtualPendingM5OpenTime,resultNorm,profit_estimate,close_price,result_text)) return false;

   g_skipCycleState=SkipCycleNextStateFromResult(resultNorm);
   g_skipLastResult=UpperText(resultNorm);
   g_skipLastSent=false;
   Print("Skip loss: avaliacao virtual fechada. sym=",_Symbol," dir=",g_skipVirtualPendingDir," result=",resultNorm," next_state=",SkipCycleStateLabel(g_skipCycleState));
   ClearSkipVirtualPending();
   return true;
  }

void ProcessScheduledSignal()
  {
   datetime m5_open=GetQuadranteOpenByIndex(0);
   if(m5_open<=0) return;
   if(m5_open==g_lastSentM5OpenTime) return;

   datetime target_time=m5_open+(datetime)(4*PeriodSeconds(PERIOD_M1));
   datetime send_time=target_time-(datetime)GetSignalLeadSeconds();
   datetime current_m1_open=GetLatestM1BarOpenTime();
   if(current_m1_open<=0) return;
   datetime now=TimeCurrent();
   bool within_live_window=(now>=send_time && now<target_time);
   bool at_signal_bar_birth=(current_m1_open==target_time);
   if(current_m1_open>target_time) return;
   if(!within_live_window && !at_signal_bar_birth) return;

   if(!PassesRecentAcceptanceFilter())
     {
      string reason="Aceitacao recente bloqueou sinal. hit="+DoubleToString(g_lastRecentAcceptanceHitRate,1)+
                    "% min="+DoubleToString(InpRecentAcceptancePercent,1)+"% sinais="+IntegerToString(g_lastRecentAcceptanceSignals);
      Print(reason);
      g_lastSentM5OpenTime=m5_open;
      return;
     }

   bool trend_passed=true;
   int regime=QD_REGIME_LATERAL;
   int aligned_bars=0;
   double slope_points=0.0;
   if(!PassesTrendFilterForM5(m5_open,regime,aligned_bars,slope_points,trend_passed))
     {
      Print("Filtro regime: sem dados suficientes para avaliar. sym=",_Symbol);
      g_lastSentM5OpenTime=m5_open;
      return;
     }
   if(!trend_passed)
     {
      Print("Filtro regime bloqueou sinal. sym=",_Symbol,
            " regime=",MarketRegimeLabel(regime),
            " alinhadas=",IntegerToString(aligned_bars),
            " slope=",DoubleToString(slope_points,1)," pts");
      g_lastSentM5OpenTime=m5_open;
      return;
     }

   if(g_skipUntilLossEnabled)
     {
      if(g_skipVirtualPendingM5OpenTime>0) return;
      if(g_skipCycleState==Q_SKIP_SEND_NEXT)
        {
         if(SendPanelSignal(m5_open,target_time))
            g_lastSentM5OpenTime=m5_open;
         return;
        }

      string dir="";
      string sym="";
      int ts=0;
      string signal_key="";
      string fonte="";
      if(!BuildSignalMetadata(m5_open,target_time,dir,sym,ts,signal_key,fonte)) return;
      g_skipVirtualPendingM5OpenTime=m5_open;
      g_skipVirtualPendingDir=dir;
      g_lastSentM5OpenTime=m5_open;
      Print("Skip loss: sinal virtual ignorado aguardando LOSS. sym=",_Symbol," dir=",dir," signal_key=",signal_key);
      return;
     }

   if(SendPanelSignal(m5_open,target_time))
      g_lastSentM5OpenTime=m5_open;
  }

void ProcessScheduledResult()
  {
   ProcessSkipVirtualPendingResult();
   ProcessRealPendingResult();
  }

bool CalcSignalOutcome(const datetime m5_open_time,int &guide_sign,int &target_sign,string &result_text,color &result_color)
  {
   guide_sign=0;
   target_sign=0;
   result_text="";
   result_color=clrSilver;

   MqlRates guide;
   if(!GetM1CandleByTime(m5_open_time,guide,true)) return false;

   guide_sign=SignFromCandle(guide.open,guide.close);
   if(guide_sign==0) return false;

   const datetime target_time=m5_open_time+(datetime)(4*PeriodSeconds(PERIOD_M1));
   MqlRates target;
   if(!TryGetClosedTargetCandle(m5_open_time,target)) return false;

   target_sign=SignFromCandle(target.open,target.close);
   if(target_sign==0 && InpDojiHandling==DOJI_IGNORE) return false;

   if(target_sign==guide_sign)
     {
      result_text="WIN";
      result_color=clrLime;
     }
   else
     {
      result_text="LOSS";
      result_color=clrTomato;
     }

   return true;
  }

bool GetTargetCandle(const datetime m5_open_time,MqlRates &target)
  {
   const datetime target_time=m5_open_time+(datetime)(4*PeriodSeconds(PERIOD_M1));
   if(!IsM1BarClosedOnChart(target_time)) return false;
   return GetM1CandleByTime(target_time,target,false);
  }

bool GetTargetCandlePreview(const datetime m5_open_time,MqlRates &target)
  {
   const datetime target_time=m5_open_time+(datetime)(4*PeriodSeconds(PERIOD_M1));
   if(!HasM1BarStarted(target_time)) return false;
   return GetM1CandleByTime(target_time,target,false);
  }

bool GetM1CandleByShift(const int shift,MqlRates &rate)
  {
   MqlRates tmp[];
   ArraySetAsSeries(tmp,true);
   if(CopyRates(_Symbol,PERIOD_M1,shift,1,tmp)!=1) return false;
   rate=tmp[0];
   return true;
  }

bool GetM1CandleByTime(const datetime bar_time,MqlRates &rate,const bool require_closed=true)
  {
   if(bar_time<=0) return false;
   int shift=iBarShift(_Symbol,PERIOD_M1,bar_time,true);
   if(shift<0) return false;
   if(require_closed && shift<1) return false;
   if(!GetM1CandleByShift(shift,rate)) return false;
   return (rate.time==bar_time);
  }

bool CalcM1Range(const int first_shift,const int count,double &min_low,double &max_high)
  {
   MqlRates tmp[];
   ArraySetAsSeries(tmp,true);
   if(CopyRates(_Symbol,PERIOD_M1,first_shift,count,tmp)!=count) return false;

   min_low=tmp[0].low;
   max_high=tmp[0].high;
   for(int i=1;i<count;i++)
     {
      if(tmp[i].low<min_low) min_low=tmp[i].low;
      if(tmp[i].high>max_high) max_high=tmp[i].high;
     }
   return true;
  }

void DeleteObjectsByPrefix(const string prefix,const string except_name)
  {
   const int total=ObjectsTotal(0,-1,-1);
   for(int i=total-1;i>=0;i--)
     {
      const string name=ObjectName(0,i);
      if(name==except_name) continue;
      if(StringFind(name,prefix)==0) ObjectDelete(0,name);
     }
  }

long ExtractObjectTime(const string name,const string marker)
  {
   const string prefix=InpObjectPrefix+marker;
   if(StringFind(name,prefix)!=0) return -1;

   const string suffix=StringSubstr(name,StringLen(prefix));
   if(suffix=="") return -1;
   return (long)StringToInteger(suffix);
  }

void CleanupOldDrawObjects(const datetime oldest_time_to_keep)
  {
   const int total=ObjectsTotal(0,-1,-1);
   for(int i=total-1;i>=0;i--)
     {
      const string name=ObjectName(0,i);
      long object_time=ExtractObjectTime(name,"G_");
      if(object_time<0) object_time=ExtractObjectTime(name,"R_");
      if(object_time<0) object_time=ExtractObjectTime(name,"S_");
      if(object_time<0) continue;

      if((datetime)object_time<oldest_time_to_keep) ObjectDelete(0,name);
     }
  }

void SetPanelLabel(const string name,const string text,const int x,const int y,const int font_size,const color text_color)
  {
   if(ObjectFind(0,name)<0) ObjectCreate(0,name,OBJ_LABEL,0,0,0);
   ObjectSetInteger(0,name,OBJPROP_CORNER,CORNER_LEFT_UPPER);
   ObjectSetInteger(0,name,OBJPROP_XDISTANCE,x);
   ObjectSetInteger(0,name,OBJPROP_YDISTANCE,y);
   ObjectSetInteger(0,name,OBJPROP_FONTSIZE,font_size);
   ObjectSetInteger(0,name,OBJPROP_COLOR,text_color);
   ObjectSetString(0,name,OBJPROP_FONT,"Arial Bold");
   ObjectSetString(0,name,OBJPROP_TEXT,text);
   ObjectSetInteger(0,name,OBJPROP_SELECTABLE,false);
   ObjectSetInteger(0,name,OBJPROP_SELECTED,false);
   ObjectSetInteger(0,name,OBJPROP_HIDDEN,true);
  }

void DrawStatsPanel(
   const int candles_count,
   const int draw_limit,
   const int signals,
   const int gains,
   const int losses,
   const int ignored,
   const int blocked_wins,
   const int blocked_losses,
   const double winrate,
   const string warn
)
  {
   const string panel_name=InpObjectPrefix+"PANEL_BG";
   if(ObjectFind(0,panel_name)<0) ObjectCreate(0,panel_name,OBJ_RECTANGLE_LABEL,0,0,0);

   ObjectSetInteger(0,panel_name,OBJPROP_CORNER,CORNER_LEFT_UPPER);
   ObjectSetInteger(0,panel_name,OBJPROP_XDISTANCE,8);
   ObjectSetInteger(0,panel_name,OBJPROP_YDISTANCE,18);
   ObjectSetInteger(0,panel_name,OBJPROP_XSIZE,520);
   ObjectSetInteger(0,panel_name,OBJPROP_YSIZE,240);
   ObjectSetInteger(0,panel_name,OBJPROP_BGCOLOR,clrBlack);
   ObjectSetInteger(0,panel_name,OBJPROP_BORDER_TYPE,BORDER_FLAT);
   ObjectSetInteger(0,panel_name,OBJPROP_COLOR,clrDimGray);
   ObjectSetInteger(0,panel_name,OBJPROP_BACK,false);
   ObjectSetInteger(0,panel_name,OBJPROP_SELECTABLE,false);
   ObjectSetInteger(0,panel_name,OBJPROP_SELECTED,false);
   ObjectSetInteger(0,panel_name,OBJPROP_HIDDEN,true);

   SetPanelLabel(InpObjectPrefix+"PANEL_TITLE","QUADRANTE M5/M1 FILTRADO",20,24,14,clrWhite);
   SetPanelLabel(InpObjectPrefix+"PANEL_INFO1","Candles: "+IntegerToString(candles_count)+" | Quadrantes: "+IntegerToString(draw_limit),20,48,11,clrWhite);
   SetPanelLabel(InpObjectPrefix+"PANEL_INFO2","Sinais enviados: "+IntegerToString(signals)+" | Gains: "+IntegerToString(gains)+" | Loss: "+IntegerToString(losses),20,68,11,clrWhite);
   SetPanelLabel(InpObjectPrefix+"PANEL_INFO3","Bloqueados/ignorados: "+IntegerToString(ignored),20,88,11,clrSilver);
   SetPanelLabel(InpObjectPrefix+"PANEL_INFO4","Bloq. WIN: "+IntegerToString(blocked_wins)+" | Bloq. LOSS: "+IntegerToString(blocked_losses),20,106,11,clrGainsboro);
   SetPanelLabel(InpObjectPrefix+"PANEL_WINRATE","WINRATE FILTRADO: "+DoubleToString(winrate,2)+"%",20,126,16,(winrate>=50.0 ? clrLime : clrTomato));
   SetPanelLabel(InpObjectPrefix+"PANEL_SKIP_STATUS",SkipCycleStatusText(),20,150,10,(g_skipUntilLossEnabled ? clrGold : clrSilver));
   SetPanelLabel(InpObjectPrefix+"PANEL_ACCEPT_STATUS",RecentAcceptanceStatusText(),20,170,10,(g_recentAcceptanceEnabled ? (g_lastRecentAcceptancePassed ? clrAqua : clrTomato) : clrSilver));
   SetPanelLabel(InpObjectPrefix+"PANEL_TREND_STATUS",TrendFilterStatusText(),20,190,10,(g_trendFilterEnabled ? (g_lastTrendPassed ? clrAqua : clrTomato) : clrSilver));
   SetPanelButton(
      InpObjectPrefix+"SKIP_BTN",
      (g_skipUntilLossEnabled ? "PULAR 1 LOSS: ON" : "PULAR 1 LOSS: OFF"),
      350,
      144,
      150,
      22,
      (g_skipUntilLossEnabled ? clrDarkGreen : clrFireBrick),
      clrWhite
   );
   SetPanelButton(
      InpObjectPrefix+"ACCEPT_BTN",
      "ACEITACAO "+DoubleToString(InpRecentAcceptancePercent,0)+": "+(g_recentAcceptanceEnabled ? "ON" : "OFF"),
      350,
      168,
      150,
      22,
      (g_recentAcceptanceEnabled ? clrDarkGreen : clrFireBrick),
      clrWhite
   );
   SetPanelButton(
      InpObjectPrefix+"TREND_BTN",
      (g_trendFilterEnabled ? "TENDENCIA: ON" : "TENDENCIA: OFF"),
      330,
      192,
      170,
      22,
      (g_trendFilterEnabled ? clrDarkGreen : clrFireBrick),
      clrWhite
   );

   if(warn!="")
      SetPanelLabel(InpObjectPrefix+"PANEL_WARN",warn,20,216,10,clrGold);
   else
      ObjectDelete(0,InpObjectPrefix+"PANEL_WARN");
  }

void CalcStatsForLimit(const int limit,int &signals,int &gains,int &losses,int &ignored)
  {
   signals=0;
   gains=0;
   losses=0;
   ignored=0;
   if(limit<=0) return;

   for(int i=0;i<limit;i++)
     {
      const datetime m5_open=GetQuadranteOpenByIndex(i);
      if(m5_open==0) break;

      int guide_sign=0;
      int target_sign=0;
      string result_text="";
      color result_color=clrSilver;
      if(!CalcSignalOutcome(m5_open,guide_sign,target_sign,result_text,result_color)) continue;

      bool trend_passed=true;
      int regime=QD_REGIME_LATERAL;
      int aligned_bars=0;
      double slope_points=0.0;
      if(!PassesTrendFilterForM5(m5_open,regime,aligned_bars,slope_points,trend_passed) || !trend_passed)
        {
         ignored++;
         continue;
        }

      signals++;
      if(result_text=="WIN") gains++;
      else if(result_text=="LOSS") losses++;
      else ignored++;
     }
  }

bool CalcRecentAcceptanceStatsAtShift(const int candidate_shift,const datetime min_m5_open,int &signals,int &gains,int &losses,double &hitrate)
  {
   signals=0;
   gains=0;
   losses=0;
   hitrate=0.0;

   int lookback=(InpSorosGaleLevels<1 ? 1 : InpSorosGaleLevels);
   for(int offset=1; offset<=lookback; offset++)
     {
      int shift=candidate_shift+offset;
      datetime m5_open=GetQuadranteOpenByIndex(shift);
      if(m5_open<=0) break;
      if(min_m5_open>0 && m5_open<min_m5_open) break;

      int guide_sign=0;
      int target_sign=0;
      string result_text="";
      color result_color=clrSilver;
      if(!CalcSignalOutcome(m5_open,guide_sign,target_sign,result_text,result_color)) continue;

      bool trend_passed=true;
      int regime=QD_REGIME_LATERAL;
      int aligned_bars=0;
      double slope_points=0.0;
      if(!PassesTrendFilterForM5(m5_open,regime,aligned_bars,slope_points,trend_passed) || !trend_passed) continue;

      if(result_text=="WIN")
        {
         signals++;
         gains++;
        }
      else if(result_text=="LOSS")
        {
         signals++;
         losses++;
        }
     }

   if(signals>0) hitrate=(double)gains*100.0/(double)signals;
   return (signals>0);
  }

bool PassesRecentAcceptanceFilterAtShift(const int candidate_shift,const datetime min_m5_open)
  {
   if(!g_recentAcceptanceEnabled) return true;

   int signals=0;
   int gains=0;
   int losses=0;
   double hitrate=0.0;
   bool has_stats=CalcRecentAcceptanceStatsAtShift(candidate_shift,min_m5_open,signals,gains,losses,hitrate);
   return (has_stats && (hitrate+0.0000001>=InpRecentAcceptancePercent));
  }

void CalcFilteredStatsForLimitDetailed(
   const int limit,
   int &signals,
   int &gains,
   int &losses,
   int &ignored,
   int &blocked_wins,
   int &blocked_losses
)
  {
   signals=0;
   gains=0;
   losses=0;
   ignored=0;
   blocked_wins=0;
   blocked_losses=0;
   if(limit<=0) return;

   int skip_state=Q_SKIP_WAIT_LOSS;
   for(int i=limit-1;i>=0;i--)
     {
      datetime m5_open=GetQuadranteOpenByIndex(i);
      if(m5_open<=0) continue;

      int guide_sign=0;
      int target_sign=0;
      string result_text="";
      color result_color=clrSilver;
      if(!CalcSignalOutcome(m5_open,guide_sign,target_sign,result_text,result_color)) continue;

      bool trend_passed=true;
      int regime=QD_REGIME_LATERAL;
      int aligned_bars=0;
      double slope_points=0.0;
      if(!PassesTrendFilterForM5(m5_open,regime,aligned_bars,slope_points,trend_passed) || !trend_passed)
        {
         if(result_text=="WIN") blocked_wins++;
         else if(result_text=="LOSS") blocked_losses++;
         ignored++;
         continue;
        }

      if(!PassesRecentAcceptanceFilterAtShift(i,0))
        {
         if(result_text=="WIN") blocked_wins++;
         else if(result_text=="LOSS") blocked_losses++;
         ignored++;
         continue;
        }

      if(g_skipUntilLossEnabled)
        {
         if(skip_state==Q_SKIP_SEND_NEXT)
           {
            signals++;
            if(result_text=="WIN") gains++;
            else if(result_text=="LOSS") losses++;
            else ignored++;
           }
         else
           {
            if(result_text=="WIN") blocked_wins++;
            else if(result_text=="LOSS") blocked_losses++;
            ignored++;
           }

         skip_state=SkipCycleNextStateFromResult(result_text);
         continue;
        }

      signals++;
      if(result_text=="WIN") gains++;
      else if(result_text=="LOSS") losses++;
      else ignored++;
     }
  }

void CalcFilteredStatsForLimit(const int limit,int &signals,int &gains,int &losses,int &ignored)
  {
   int blocked_wins=0;
   int blocked_losses=0;
   CalcFilteredStatsForLimitDetailed(limit,signals,gains,losses,ignored,blocked_wins,blocked_losses);
  }

void SimulateFilteredSorosGaleStatsForPeriod(
   const datetime min_m5_open,
   const datetime max_allowed_time,
   int &cycle_signals,
   int &cycle_wins,
   int &cycle_losses,
   int &recovered_cycles,
   int &open_cycles,
   int &max_level_reached,
   int &current_level,
   int &current_hand,
   double &session_profit,
   double &next_stake,
   double &min_session_profit
)
  {
   cycle_signals=0;
   cycle_wins=0;
   cycle_losses=0;
   recovered_cycles=0;
   open_cycles=0;
   max_level_reached=1;
   current_level=1;
   current_hand=1;
   session_profit=0.0;
   min_session_profit=0.0;
   double current_stake=(InpSorosGaleInitialStake<=0.0 ? 5.0 : InpSorosGaleInitialStake);
   next_stake=current_stake;

   int total_bars=GetQuadranteBarsCount();
   if(total_bars<=0) return;

   int max_levels=(InpSorosGaleLevels<1 ? 1 : InpSorosGaleLevels);
   double payout_rate=(InpSorosGalePayoutPercent<0.0 ? 0.0 : InpSorosGalePayoutPercent/100.0);
   bool cycle_had_loss=false;
   double loss_sum=0.0;
   int skip_state=Q_SKIP_WAIT_LOSS;

   for(int i=total_bars-1;i>=0;i--)
     {
      datetime m5_open=GetQuadranteOpenByIndex(i);
      if(m5_open<=0) continue;
      if(min_m5_open>0 && m5_open<min_m5_open) continue;
      if(max_allowed_time>0 && m5_open+(datetime)PeriodSeconds(PERIOD_M5)>max_allowed_time) continue;

      int guide_sign=0;
      int target_sign=0;
      string result_text="";
      color result_color=clrSilver;
      if(!CalcSignalOutcome(m5_open,guide_sign,target_sign,result_text,result_color)) continue;

      bool trend_passed=true;
      int regime=QD_REGIME_LATERAL;
      int aligned_bars=0;
      double slope_points=0.0;
      if(!PassesTrendFilterForM5(m5_open,regime,aligned_bars,slope_points,trend_passed) || !trend_passed) continue;

      if(!PassesRecentAcceptanceFilterAtShift(i,min_m5_open)) continue;

      bool sent=true;
      if(g_skipUntilLossEnabled && skip_state!=Q_SKIP_SEND_NEXT) sent=false;
      skip_state=SkipCycleNextStateFromResult(result_text);
      if(!sent) continue;

      cycle_signals++;
      if(result_text=="WIN")
        {
         double trade_profit=current_stake*payout_rate;
         session_profit+=trade_profit;
         if(session_profit<min_session_profit) min_session_profit=session_profit;
         if(current_hand==1)
           {
            current_stake=current_stake+trade_profit;
            current_hand=2;
           }
         else
           {
            cycle_wins++;
            if(cycle_had_loss) recovered_cycles++;
            current_level=1;
            current_hand=1;
            cycle_had_loss=false;
            loss_sum=0.0;
            current_stake=(InpSorosGaleInitialStake<=0.0 ? 5.0 : InpSorosGaleInitialStake);
           }
        }
      else if(result_text=="LOSS")
        {
         session_profit-=current_stake;
         if(session_profit<min_session_profit) min_session_profit=session_profit;
         cycle_had_loss=true;
         double level_base_stake=current_stake;
         if(current_hand>=2)
           {
            double divisor=1.0+payout_rate;
            if(divisor<0.01) divisor=0.01;
            level_base_stake=current_stake/divisor;
           }
         double total_failed_risk=loss_sum+level_base_stake;
         loss_sum=total_failed_risk;
         if(current_level<max_levels)
           {
            current_level++;
            if(current_level>max_level_reached) max_level_reached=current_level;
            current_hand=1;
            current_stake=total_failed_risk/2.0;
            if(current_stake<0.01) current_stake=0.01;
           }
         else
           {
            cycle_losses++;
            current_level=1;
            current_hand=1;
            cycle_had_loss=false;
            loss_sum=0.0;
            current_stake=(InpSorosGaleInitialStake<=0.0 ? 5.0 : InpSorosGaleInitialStake);
           }
        }
     }

   if(current_level!=1 || current_hand!=1 || cycle_had_loss)
      open_cycles=1;
   next_stake=current_stake;
  }

void SimulateFilteredSorosGaleStatsForLimit(
   const int limit,
   int &cycle_signals,
   int &cycle_wins,
   int &cycle_losses,
   int &recovered_cycles,
   int &open_cycles,
   int &max_level_reached,
   int &current_level,
   int &current_hand,
   double &session_profit,
   double &next_stake,
   double &min_session_profit
)
  {
   datetime min_m5_open=0;
   if(limit>0) min_m5_open=GetQuadranteOpenByIndex(limit-1);
   SimulateFilteredSorosGaleStatsForPeriod(
      min_m5_open,
      0,
      cycle_signals,
      cycle_wins,
      cycle_losses,
      recovered_cycles,
      open_cycles,
      max_level_reached,
      current_level,
      current_hand,
      session_profit,
      next_stake,
      min_session_profit
   );
  }

void SimulateSorosGaleStatsForLimit(
   const int limit,
   int &cycle_signals,
   int &cycle_wins,
   int &cycle_losses,
   int &recovered_cycles,
   int &open_cycles,
   int &max_level_reached,
   int &current_level,
   int &current_hand,
   double &session_profit,
   double &next_stake,
   double &min_session_profit
)
  {
   cycle_signals=0;
   cycle_wins=0;
   cycle_losses=0;
   recovered_cycles=0;
   open_cycles=0;
   max_level_reached=1;
   current_level=1;
   current_hand=1;
   session_profit=0.0;
   min_session_profit=0.0;
   double current_stake=(InpSorosGaleInitialStake<=0.0 ? 5.0 : InpSorosGaleInitialStake);
   next_stake=current_stake;
   if(limit<=0) return;

   int max_levels=(InpSorosGaleLevels<1 ? 1 : InpSorosGaleLevels);
   double payout_rate=(InpSorosGalePayoutPercent<0.0 ? 0.0 : InpSorosGalePayoutPercent/100.0);
   bool cycle_had_loss=false;
   double loss_sum=0.0;

   for(int i=limit-1;i>=0;i--)
     {
      const datetime m5_open=GetQuadranteOpenByIndex(i);
      if(m5_open==0) continue;

      int guide_sign=0;
      int target_sign=0;
      string result_text="";
      color result_color=clrSilver;
      if(!CalcSignalOutcome(m5_open,guide_sign,target_sign,result_text,result_color)) continue;

      cycle_signals++;
      if(result_text=="WIN")
        {
         double trade_profit=current_stake*payout_rate;
         session_profit+=trade_profit;
         if(session_profit<min_session_profit) min_session_profit=session_profit;
         if(current_hand==1)
           {
            current_stake=current_stake+trade_profit;
            current_hand=2;
           }
         else
           {
            cycle_wins++;
            if(cycle_had_loss) recovered_cycles++;
            current_level=1;
            current_hand=1;
            cycle_had_loss=false;
            loss_sum=0.0;
            current_stake=(InpSorosGaleInitialStake<=0.0 ? 5.0 : InpSorosGaleInitialStake);
           }
        }
      else if(result_text=="LOSS")
        {
         session_profit-=current_stake;
         if(session_profit<min_session_profit) min_session_profit=session_profit;
         cycle_had_loss=true;
         double level_base_stake=current_stake;
         if(current_hand>=2)
           {
            double divisor=1.0+payout_rate;
            if(divisor<0.01) divisor=0.01;
            level_base_stake=current_stake/divisor;
           }
         double total_failed_risk=loss_sum+level_base_stake;
         if(current_level<max_levels)
           {
            current_level++;
            if(current_level>max_level_reached) max_level_reached=current_level;
            current_hand=1;
            loss_sum=total_failed_risk;
            current_stake=total_failed_risk/2.0;
            if(current_stake<0.01) current_stake=0.01;
           }
         else
           {
            cycle_losses++;
            current_level=1;
            current_hand=1;
            cycle_had_loss=false;
            loss_sum=0.0;
            current_stake=(InpSorosGaleInitialStake<=0.0 ? 5.0 : InpSorosGaleInitialStake);
           }
        }
     }

   if(current_level!=1 || current_hand!=1 || cycle_had_loss)
      open_cycles=1;
   next_stake=current_stake;
  }

void SimulateSorosGaleStats(
   int &cycle_signals,
   int &cycle_wins,
   int &cycle_losses,
   int &recovered_cycles,
   int &open_cycles,
   int &max_level_reached,
   int &current_level,
   int &current_hand,
   double &session_profit,
   double &next_stake
)
  {
   const int m5_bars=GetQuadranteBarsCount();
   const int candles_count=GetCandlesCount();
   const int limit=(candles_count<m5_bars ? candles_count : m5_bars);
   double min_session_profit=0.0;
   SimulateFilteredSorosGaleStatsForLimit(
      limit,
      cycle_signals,
      cycle_wins,
      cycle_losses,
      recovered_cycles,
      open_cycles,
      max_level_reached,
      current_level,
      current_hand,
      session_profit,
      next_stake,
      min_session_profit
   );
  }

double SorosGaleWorstCaseBankrollForLevels(const int levels)
  {
   int max_levels=(levels<1 ? 1 : levels);
   double base=(InpSorosGaleInitialStake<=0.0 ? 5.0 : InpSorosGaleInitialStake);
   double loss_sum=0.0;
   double stake=base;
   for(int level=1; level<=max_levels; level++)
     {
      loss_sum+=stake;
      if(level<max_levels)
        {
         stake=loss_sum/2.0;
         if(stake<0.01) stake=0.01;
        }
     }
   return loss_sum;
  }

double SorosGaleWorstCaseBankroll()
  {
   return SorosGaleWorstCaseBankrollForLevels((InpSorosGaleLevels<1 ? 1 : InpSorosGaleLevels));
  }

double SorosGaleMaxFirstHandStake()
  {
   int max_levels=(InpSorosGaleLevels<1 ? 1 : InpSorosGaleLevels);
   double base=(InpSorosGaleInitialStake<=0.0 ? 5.0 : InpSorosGaleInitialStake);
   double loss_sum=0.0;
   double stake=base;
   for(int level=1; level<max_levels; level++)
     {
      loss_sum+=stake;
      stake=loss_sum/2.0;
      if(stake<0.01) stake=0.01;
     }
   return stake;
  }

double SorosGaleMaxSecondHandStake()
  {
   double payout_rate=(InpSorosGalePayoutPercent<0.0 ? 0.0 : InpSorosGalePayoutPercent/100.0);
   double first_hand=SorosGaleMaxFirstHandStake();
   return first_hand*(1.0+payout_rate);
  }

void DrawSorosGalePanel(
   const int cycle_signals,
   const int cycle_wins,
   const int cycle_losses,
   const int recovered_cycles,
   const int open_cycles,
   const int current_level,
   const int current_hand,
   const double session_profit,
   const double next_stake
)
  {
   const string panel_name=InpObjectPrefix+"SG_PANEL_BG";
   if(ObjectFind(0,panel_name)<0) ObjectCreate(0,panel_name,OBJ_RECTANGLE_LABEL,0,0,0);

   ObjectSetInteger(0,panel_name,OBJPROP_CORNER,CORNER_LEFT_UPPER);
   ObjectSetInteger(0,panel_name,OBJPROP_XDISTANCE,8);
   ObjectSetInteger(0,panel_name,OBJPROP_YDISTANCE,248);
   ObjectSetInteger(0,panel_name,OBJPROP_XSIZE,355);
   ObjectSetInteger(0,panel_name,OBJPROP_YSIZE,228);
   ObjectSetInteger(0,panel_name,OBJPROP_BGCOLOR,clrBlack);
   ObjectSetInteger(0,panel_name,OBJPROP_BORDER_TYPE,BORDER_FLAT);
   ObjectSetInteger(0,panel_name,OBJPROP_COLOR,clrDimGray);
   ObjectSetInteger(0,panel_name,OBJPROP_BACK,false);
   ObjectSetInteger(0,panel_name,OBJPROP_SELECTABLE,false);
   ObjectSetInteger(0,panel_name,OBJPROP_SELECTED,false);
   ObjectSetInteger(0,panel_name,OBJPROP_HIDDEN,true);

   int resolved_cycles=cycle_wins+cycle_losses;
   double cycle_winrate=0.0;
   if(resolved_cycles>0) cycle_winrate=(double)cycle_wins*100.0/(double)resolved_cycles;

   string phase_text="Nivel "+IntegerToString(current_level)+" | Mao "+IntegerToString(current_hand);
   if(open_cycles<=0) phase_text="Sem ciclo aberto";
   string saldo_text="SALDO TEORICO: "+FormatMoneyBr(session_profit);
   color saldo_color=(session_profit>=0.0 ? clrLime : clrTomato);
   string stake_text="Entrada inicial: "+FormatMoneyBr((InpSorosGaleInitialStake<=0.0 ? 5.0 : InpSorosGaleInitialStake))+
                     " | Payout: "+DoubleToString((InpSorosGalePayoutPercent<0.0 ? 0.0 : InpSorosGalePayoutPercent),2)+"%";
   string prox_text="Proxima mao teorica: "+FormatMoneyBr(next_stake);
   string bankroll_text="Banca minima teorica: "+FormatMoneyBr(SorosGaleWorstCaseBankroll());
   string max_hand1_text="Maior 1a mao: "+FormatMoneyBr(SorosGaleMaxFirstHandStake());
   string max_hand2_text="Maior 2a mao: "+FormatMoneyBr(SorosGaleMaxSecondHandStake());

   SetPanelLabel(InpObjectPrefix+"SG_TITLE","SOROS GALE FILTRADO",20,254,14,clrWhite);
   SetPanelLabel(InpObjectPrefix+"SG_INFO1","Niveis: "+IntegerToString((InpSorosGaleLevels<1 ? 1 : InpSorosGaleLevels))+" | Sinais enviados: "+IntegerToString(cycle_signals),20,278,11,clrWhite);
   SetPanelLabel(InpObjectPrefix+"SG_INFO2","Ciclos gain: "+IntegerToString(cycle_wins)+" | Ciclos loss: "+IntegerToString(cycle_losses),20,298,11,clrWhite);
   SetPanelLabel(InpObjectPrefix+"SG_INFO3","Recuperados: "+IntegerToString(recovered_cycles)+" | Abertos: "+IntegerToString(open_cycles),20,318,11,clrSilver);
   SetPanelLabel(InpObjectPrefix+"SG_INFO4",phase_text,20,338,11,clrGainsboro);
   SetPanelLabel(InpObjectPrefix+"SG_INFO5",stake_text,20,358,10,clrWhite);
   SetPanelLabel(InpObjectPrefix+"SG_INFO6",prox_text,20,376,10,clrGainsboro);
   SetPanelLabel(InpObjectPrefix+"SG_INFO7",bankroll_text,20,394,10,clrGold);
   SetPanelLabel(InpObjectPrefix+"SG_INFO8",max_hand1_text,20,412,10,clrWhite);
   SetPanelLabel(InpObjectPrefix+"SG_INFO9",max_hand2_text,20,430,10,clrWhite);
   SetPanelLabel(InpObjectPrefix+"SG_WINRATE","ACERTIVIDADE CICLO: "+DoubleToString(cycle_winrate,2)+"%",20,448,12,(cycle_winrate>=50.0 ? clrLime : clrTomato));
   SetPanelLabel(InpObjectPrefix+"SG_SALDO",saldo_text,20,466,14,saldo_color);
  }

void UpdateTesterBacktestSummary()
  {
   if(!IsBacktestMode())
     {
      g_testerSummaryM5Bars=-1;
      g_testerSummaryAnchorTime=0;
      g_testerStartTime=0;
      return;
     }

   datetime current_m5_open=GetQuadranteOpenByIndex(0);
   if(current_m5_open<=0) return;
   if(g_testerStartTime<=0) g_testerStartTime=current_m5_open;
   if(current_m5_open==g_testerSummaryAnchorTime) return;

   const int total_bars=GetQuadranteBarsCount();
   if(total_bars<=0) return;
   datetime now=TimeCurrent();
   int cycle_signals=0;
   int cycle_wins=0;
   int cycle_losses=0;
   int recovered_cycles=0;
   int open_cycles=0;
   int max_level_reached=1;
   int current_level=1;
   int current_hand=1;
   double session_profit=0.0;
   double next_stake=0.0;
   double min_session_profit=0.0;
   SimulateFilteredSorosGaleStatsForPeriod(
      g_testerStartTime,
      now,
      cycle_signals,
      cycle_wins,
      cycle_losses,
      recovered_cycles,
      open_cycles,
      max_level_reached,
      current_level,
      current_hand,
      session_profit,
      next_stake,
      min_session_profit
   );

   double suggested_bankroll=SorosGaleWorstCaseBankrollForLevels(max_level_reached);
   double cumulative_floor=-min_session_profit;
   if(cumulative_floor>suggested_bankroll) suggested_bankroll=cumulative_floor;

   g_testerSummaryM5Bars=cycle_signals;
   g_testerSummaryAnchorTime=current_m5_open;
   g_testerCycleWins=cycle_wins;
   g_testerCycleLosses=cycle_losses;
   g_testerMaxLevelReached=max_level_reached;
   g_testerSessionProfit=session_profit;
   g_testerMinSessionProfit=min_session_profit;
   g_testerSuggestedBankroll=suggested_bankroll;
  }

void DrawTesterBacktestPanel()
  {
   const string panel_name=InpObjectPrefix+"BT_PANEL_BG";
   if(!IsBacktestMode())
     {
      DeleteObjectsByPrefix(InpObjectPrefix+"BT_","");
      return;
     }

   UpdateTesterBacktestSummary();

   if(ObjectFind(0,panel_name)<0) ObjectCreate(0,panel_name,OBJ_RECTANGLE_LABEL,0,0,0);
   ObjectSetInteger(0,panel_name,OBJPROP_CORNER,CORNER_LEFT_UPPER);
   ObjectSetInteger(0,panel_name,OBJPROP_XDISTANCE,812);
   ObjectSetInteger(0,panel_name,OBJPROP_YDISTANCE,18);
   ObjectSetInteger(0,panel_name,OBJPROP_XSIZE,330);
   ObjectSetInteger(0,panel_name,OBJPROP_YSIZE,156);
   ObjectSetInteger(0,panel_name,OBJPROP_BGCOLOR,clrBlack);
   ObjectSetInteger(0,panel_name,OBJPROP_BORDER_TYPE,BORDER_FLAT);
   ObjectSetInteger(0,panel_name,OBJPROP_COLOR,clrDimGray);
   ObjectSetInteger(0,panel_name,OBJPROP_BACK,false);
   ObjectSetInteger(0,panel_name,OBJPROP_SELECTABLE,false);
   ObjectSetInteger(0,panel_name,OBJPROP_SELECTED,false);
   ObjectSetInteger(0,panel_name,OBJPROP_HIDDEN,true);

   color saldo_color=(g_testerSessionProfit>=0.0 ? clrLime : clrTomato);
   int resolved_cycles=g_testerCycleWins+g_testerCycleLosses;
   string cycles_text="Ciclos gain: "+IntegerToString(g_testerCycleWins)+" | Ciclos loss: "+IntegerToString(g_testerCycleLosses);
   string resolved_text="Ciclos fechados: "+IntegerToString(resolved_cycles);
   string levels_text="Maior nivel no periodo: "+IntegerToString(g_testerMaxLevelReached)+" / "+IntegerToString((InpSorosGaleLevels<1 ? 1 : InpSorosGaleLevels));
   string support_text="Banca sugerida no periodo: "+FormatMoneyBr(g_testerSuggestedBankroll);
   string floor_text="Pior saldo acumulado: "+FormatMoneyBr(g_testerMinSessionProfit);
   string saldo_text="SALDO ACUMULADO: "+FormatMoneyBr(g_testerSessionProfit);

   SetPanelLabel(InpObjectPrefix+"BT_TITLE","BACKTEST ACUMULADO",824,24,14,clrWhite);
   SetPanelLabel(InpObjectPrefix+"BT_INFO1",cycles_text,824,48,11,clrWhite);
   SetPanelLabel(InpObjectPrefix+"BT_INFO2",resolved_text,824,68,11,clrSilver);
   SetPanelLabel(InpObjectPrefix+"BT_INFO3",levels_text,824,88,11,clrWhite);
   SetPanelLabel(InpObjectPrefix+"BT_INFO4",support_text,824,108,10,clrGold);
   SetPanelLabel(InpObjectPrefix+"BT_INFO5",floor_text,824,126,10,clrGainsboro);
   SetPanelLabel(InpObjectPrefix+"BT_SALDO",saldo_text,824,146,14,saldo_color);
  }

void WriteBacktestReportTxt()
  {
   if(!ShouldWriteBacktestReport()) return;

   const int m5_bars=GetQuadranteBarsCount();
   const int full_limit=m5_bars;
   const int candles_count=GetCandlesCount();
   const int draw_limit=(candles_count<m5_bars ? candles_count : m5_bars);

   int signals=0,gains=0,losses=0,ignored=0;
   CalcFilteredStatsForLimit(full_limit,signals,gains,losses,ignored);

   int sg_cycle_signals=0,sg_cycle_wins=0,sg_cycle_losses=0,sg_recovered_cycles=0,sg_open_cycles=0,sg_max_level_reached=1,sg_current_level=1,sg_current_hand=1;
   double sg_session_profit=0.0,sg_next_stake=0.0,sg_min_session_profit=0.0;
   SimulateFilteredSorosGaleStatsForLimit(
      full_limit,
      sg_cycle_signals,
      sg_cycle_wins,
      sg_cycle_losses,
      sg_recovered_cycles,
      sg_open_cycles,
      sg_max_level_reached,
      sg_current_level,
      sg_current_hand,
      sg_session_profit,
      sg_next_stake,
      sg_min_session_profit
   );

   datetime first_result_ts=0;
   datetime last_result_ts=0;

   for(int i=full_limit-1;i>=0;i--)
     {
      datetime m5_open=GetQuadranteOpenByIndex(i);
      if(m5_open<=0) continue;

      int guide_sign=0;
      int target_sign=0;
      string result_text="";
      color result_color=clrSilver;
      if(!CalcSignalOutcome(m5_open,guide_sign,target_sign,result_text,result_color)) continue;

      datetime result_ts=m5_open+(datetime)(4*PeriodSeconds(PERIOD_M1));
      if(first_result_ts<=0 || result_ts<first_result_ts) first_result_ts=result_ts;
      if(result_ts>last_result_ts) last_result_ts=result_ts;

      string result_norm="ignored";
      if(result_text=="WIN") result_norm="win";
      else if(result_text=="LOSS") result_norm="loss";

     }

   string file_name=BacktestReportFileName();
   int handle=FileOpen(file_name,FILE_WRITE|FILE_TXT|FILE_ANSI|FILE_COMMON);
   if(handle==INVALID_HANDLE)
     {
      Print("Quadrante backtest: falha ao abrir arquivo ",file_name," erro=",IntegerToString(GetLastError()));
      return;
     }

   string period_start=(first_result_ts>0 ? TimeToString(first_result_ts,TIME_DATE) : "-");
   string period_end=(last_result_ts>0 ? TimeToString(last_result_ts,TIME_DATE) : "-");
   double worst_case_bankroll=SorosGaleWorstCaseBankroll();
   double required_bankroll=worst_case_bankroll;
   double cumulative_floor=-sg_min_session_profit;
   if(cumulative_floor>required_bankroll) required_bankroll=cumulative_floor;
   int resolved_cycles=sg_cycle_wins+sg_cycle_losses;
   double cycle_winrate=0.0;
   if(resolved_cycles>0) cycle_winrate=(double)sg_cycle_wins*100.0/(double)resolved_cycles;

   FileWrite(handle,"RELATORIO DE BACKTEST - QUADRANTE M5/M1");
   FileWrite(handle,"Ativo: "+_Symbol);
   FileWrite(handle,"Timeframe: "+GetTimeframeLabel());
   FileWrite(handle,"Fonte sinal painel: "+TrimText(InpSignalFonte));
   FileWrite(handle,"Filtro regime: "+string(g_trendFilterEnabled ? "ON" : "OFF"));
   FileWrite(handle,"Regra regime: lateral = todos os sinais | tendencia = somente a favor");
   FileWrite(handle,"EMA regime: "+IntegerToString(MathMax(2,InpTrendMAPeriod))+
                    " | lookback: "+IntegerToString(MathMax(5,InpTrendLookbackBars))+
                    " | alinhadas min: "+IntegerToString(MathMax(1,MathMin(MathMax(5,InpTrendLookbackBars),InpTrendMinAlignedBars)))+
                    " | slope min: "+DoubleToString(InpTrendSlopeMinPoints,1)+" pts");
   FileWrite(handle,"Periodo analisado: "+period_start+" ate "+period_end);
   FileWrite(handle,"Atualizado em: "+TimeToString(TimeCurrent(),TIME_DATE|TIME_SECONDS));
   FileWrite(handle,"");
   FileWrite(handle,"RESUMO DO PERIODO");
   FileWrite(handle,"Candles do periodo inteiro: "+IntegerToString(full_limit));
   FileWrite(handle,"Niveis: "+IntegerToString((InpSorosGaleLevels<1 ? 1 : InpSorosGaleLevels)));
   FileWrite(handle,"Maior nivel atingido no periodo: "+IntegerToString(sg_max_level_reached));
   FileWrite(handle,"Entrada inicial: "+FormatMoneyBr((InpSorosGaleInitialStake<=0.0 ? 5.0 : InpSorosGaleInitialStake)));
   FileWrite(handle,"Payout: "+DoubleToString((InpSorosGalePayoutPercent<0.0 ? 0.0 : InpSorosGalePayoutPercent),2)+"%");
   FileWrite(handle,"Niveis configurados aguentam o periodo: "+string(sg_max_level_reached <= (InpSorosGaleLevels<1 ? 1 : InpSorosGaleLevels) ? "SIM" : "NAO"));
   FileWrite(handle,"Pior saldo acumulado: "+FormatMoneyBr(sg_min_session_profit));
   FileWrite(handle,"Banca sugerida para o periodo: "+FormatMoneyBr(required_bankroll));
   FileWrite(handle,"Saldo acumulado do periodo: "+FormatMoneyBr(sg_session_profit));
   FileClose(handle);

   if(!g_backtestReportPathLogged)
     {
      Print("Quadrante backtest: relatorio salvo em Common\\Files: ",file_name);
      g_backtestReportPathLogged=true;
     }
  }

void DrawGuideAndSignal(const datetime m5_open_time)
  {
   MqlRates guide;
   if(!GetM1CandleByTime(m5_open_time,guide,false)) return;

   const int guide_shift=iBarShift(_Symbol,PERIOD_M1,m5_open_time,true);
   if(guide_shift<0) return;

   const int guide_sign=SignFromCandle(guide.open,guide.close);
   bool trend_passed=true;
   int regime=QD_REGIME_LATERAL;
   int aligned_bars=0;
   double slope_points=0.0;
   bool trend_info_ready=PassesTrendFilterForM5(m5_open_time,regime,aligned_bars,slope_points,trend_passed);
   bool trend_blocked=(g_trendFilterEnabled && trend_info_ready && !trend_passed);

   const color guide_color=trend_blocked ? clrDimGray : (guide_sign>0 ? clrLime : (guide_sign<0 ? clrTomato : clrSilver));
   string result_text="";
   color result_color=clrSilver;
   int result_guide_sign=0;
   int target_sign=0;
   const bool has_result=CalcSignalOutcome(m5_open_time,result_guide_sign,target_sign,result_text,result_color);

   const int range_first_shift=(guide_shift>4 ? guide_shift-4 : 0);
   const int range_count=guide_shift-range_first_shift+1;
   if(range_count>0)
     {
      double min_low=0.0,max_high=0.0;
      if(CalcM1Range(range_first_shift,range_count,min_low,max_high))
        {
         const string rect_name=InpObjectPrefix+"G_"+IntegerToString((long)m5_open_time);
         const datetime t1=m5_open_time;
         const datetime t2=m5_open_time+(datetime)PeriodSeconds(PERIOD_M5);

         if(ObjectFind(0,rect_name)<0)
            ObjectCreate(0,rect_name,OBJ_RECTANGLE,0,t1,max_high,t2,min_low);
         else
           {
            ObjectMove(0,rect_name,0,t1,max_high);
            ObjectMove(0,rect_name,1,t2,min_low);
           }

         ObjectSetInteger(0,rect_name,OBJPROP_COLOR,guide_color);
         ObjectSetInteger(0,rect_name,OBJPROP_WIDTH,1);
         ObjectSetInteger(0,rect_name,OBJPROP_BACK,true);
         ObjectSetInteger(0,rect_name,OBJPROP_SELECTABLE,false);
         ObjectSetInteger(0,rect_name,OBJPROP_SELECTED,false);
         ObjectSetInteger(0,rect_name,OBJPROP_HIDDEN,true);

         if(has_result)
           {
            const string text_name=InpObjectPrefix+"R_"+IntegerToString((long)m5_open_time);
            const datetime text_time=t1+(datetime)(PeriodSeconds(PERIOD_M5)/2);
            double text_price=max_high+((max_high-min_low)*0.15);
            if(text_price<=max_high) text_price=max_high+(Point*20.0);

            if(ObjectFind(0,text_name)<0)
               ObjectCreate(0,text_name,OBJ_TEXT,0,text_time,text_price);
            else
               ObjectMove(0,text_name,0,text_time,text_price);

            string label_text=result_text;
            color label_color=result_color;
            if(trend_blocked)
              {
               label_text="BLOQ. TENDEN.";
               label_color=clrDarkGray;
              }
            else if(g_trendFilterEnabled && trend_info_ready)
               label_text+=" "+MarketRegimeLabel(regime);

            ObjectSetString(0,text_name,OBJPROP_TEXT,label_text);
            ObjectSetInteger(0,text_name,OBJPROP_COLOR,label_color);
            ObjectSetInteger(0,text_name,OBJPROP_FONTSIZE,9);
            ObjectSetString(0,text_name,OBJPROP_FONT,"Arial Bold");
            ObjectSetInteger(0,text_name,OBJPROP_ANCHOR,ANCHOR_LOWER);
            ObjectSetInteger(0,text_name,OBJPROP_SELECTABLE,false);
            ObjectSetInteger(0,text_name,OBJPROP_SELECTED,false);
            ObjectSetInteger(0,text_name,OBJPROP_HIDDEN,true);
           }
         else
           {
            const string text_name=InpObjectPrefix+"R_"+IntegerToString((long)m5_open_time);
            const datetime text_time=t1+(datetime)(PeriodSeconds(PERIOD_M5)/2);
            double text_price=max_high+((max_high-min_low)*0.15);
            if(text_price<=max_high) text_price=max_high+(Point*20.0);

            if(ObjectFind(0,text_name)<0)
               ObjectCreate(0,text_name,OBJ_TEXT,0,text_time,text_price);
            else
               ObjectMove(0,text_name,0,text_time,text_price);

            string pending_text="PEND.";
            if(g_trendFilterEnabled && trend_info_ready)
               pending_text+=" "+MarketRegimeLabel(regime);

            ObjectSetString(0,text_name,OBJPROP_TEXT,pending_text);
            ObjectSetInteger(0,text_name,OBJPROP_COLOR,clrSilver);
            ObjectSetInteger(0,text_name,OBJPROP_FONTSIZE,9);
            ObjectSetString(0,text_name,OBJPROP_FONT,"Arial Bold");
            ObjectSetInteger(0,text_name,OBJPROP_ANCHOR,ANCHOR_LOWER);
            ObjectSetInteger(0,text_name,OBJPROP_SELECTABLE,false);
            ObjectSetInteger(0,text_name,OBJPROP_SELECTED,false);
            ObjectSetInteger(0,text_name,OBJPROP_HIDDEN,true);
           }
        }
     }

   MqlRates target;
   bool has_target_preview=GetTargetCandlePreview(m5_open_time,target);
   if(!has_target_preview)
     {
      ObjectDelete(0,InpObjectPrefix+"S_"+IntegerToString((long)m5_open_time));
      return;
     }

   const string arrow_name=InpObjectPrefix+"S_"+IntegerToString((long)m5_open_time);
   const int arrow_code=(guide_sign>=0 ? 233 : 234);
   color arrow_color=trend_blocked ? clrDimGray : (guide_sign>=0 ? clrLime : clrTomato);
   if(!has_result) arrow_color=clrSilver;
   const double y=(guide_sign>=0 ? target.low : target.high);

   if(ObjectFind(0,arrow_name)<0)
      ObjectCreate(0,arrow_name,OBJ_ARROW,0,target.time,y);
   else
      ObjectMove(0,arrow_name,0,target.time,y);

   ObjectSetInteger(0,arrow_name,OBJPROP_ARROWCODE,arrow_code);
   ObjectSetInteger(0,arrow_name,OBJPROP_COLOR,arrow_color);
   ObjectSetInteger(0,arrow_name,OBJPROP_WIDTH,1);
   ObjectSetInteger(0,arrow_name,OBJPROP_SELECTABLE,false);
   ObjectSetInteger(0,arrow_name,OBJPROP_SELECTED,false);
   ObjectSetInteger(0,arrow_name,OBJPROP_HIDDEN,true);
  }

void CalcStats(int &signals,int &gains,int &losses,int &ignored,int &blocked_wins,int &blocked_losses)
  {
   const int m5_bars=GetQuadranteBarsCount();
   const int candles_count=GetCandlesCount();
   const int limit=(candles_count<m5_bars ? candles_count : m5_bars);
   CalcFilteredStatsForLimitDetailed(limit,signals,gains,losses,ignored,blocked_wins,blocked_losses);
  }

void UpdateAll()
  {
   const int m5_bars=GetQuadranteBarsCount();
   const int candles_count=GetCandlesCount();
   const int draw_limit=(candles_count<m5_bars ? candles_count : m5_bars);
   datetime oldest_time_to_keep=0;
   if(draw_limit>0) oldest_time_to_keep=GetQuadranteOpenByIndex(draw_limit-1);

   for(int i=0;i<draw_limit;i++)
     {
      const datetime m5_open=GetQuadranteOpenByIndex(i);
      if(m5_open==0) break;
      DrawGuideAndSignal(m5_open);
     }

   if(oldest_time_to_keep>0) CleanupOldDrawObjects(oldest_time_to_keep);

   int signals=0,gains=0,losses=0,ignored=0,blocked_wins=0,blocked_losses=0;
   CalcStats(signals,gains,losses,ignored,blocked_wins,blocked_losses);

   int sg_cycle_signals=0,sg_cycle_wins=0,sg_cycle_losses=0,sg_recovered_cycles=0,sg_open_cycles=0,sg_max_level_reached=1,sg_current_level=1,sg_current_hand=1;
   double sg_session_profit=0.0,sg_next_stake=0.0;
   SimulateSorosGaleStats(
      sg_cycle_signals,
      sg_cycle_wins,
      sg_cycle_losses,
      sg_recovered_cycles,
      sg_open_cycles,
      sg_max_level_reached,
      sg_current_level,
      sg_current_hand,
      sg_session_profit,
      sg_next_stake
   );

   string warn="";
   if(_Period!=PERIOD_M1) warn="(Anexe em M1 para ver a estratégia exatamente como descrita)\n";

   double winrate=0.0;
   if(signals>0) winrate=(double)gains*100.0/(double)signals;
   RefreshRecentAcceptancePreview();
   RefreshTrendFilterPreview();

   string txt=warn;
   txt+="Quadrante (Guia: 1a M1 do M5 | Alvo: 4a M1 apos a guia)\n";
   txt+="Candles configuradas: "+IntegerToString(candles_count)+" | Quadrantes desenhados: "+IntegerToString(draw_limit)+"\n";
   txt+="Sinais: "+IntegerToString(signals)+" | Gains: "+IntegerToString(gains)+" | Loss: "+IntegerToString(losses)+" | Ignorados: "+IntegerToString(ignored)+"\n";
   txt+="Bloq. WIN: "+IntegerToString(blocked_wins)+" | Bloq. LOSS: "+IntegerToString(blocked_losses)+"\n";
   txt+="WinRate: "+DoubleToString(winrate,2)+"%";

   DrawStatsPanel(candles_count,draw_limit,signals,gains,losses,ignored,blocked_wins,blocked_losses,winrate,warn);
   DrawSorosGalePanel(
      sg_cycle_signals,
      sg_cycle_wins,
      sg_cycle_losses,
      sg_recovered_cycles,
      sg_open_cycles,
      sg_current_level,
      sg_current_hand,
      sg_session_profit,
      sg_next_stake
   );
   DrawTesterBacktestPanel();
  }

void RunRealtimeCycle(const string source)
  {
   RefreshQuadranteCache();
   datetime current_m1_open=iTime(_Symbol,PERIOD_M1,0);
   bool is_new_m1=(current_m1_open>0 && current_m1_open!=g_lastPulseM1OpenTime);

   if(is_new_m1)
     {
      g_lastPulseM1OpenTime=current_m1_open;
      Print("Pulse ",source," sym=",_Symbol,
            " tf=",GetTimeframeLabel(),
            " offline=",IntegerToString((IsOfflineChartMode() ? 1 : 0)),
            " m1=",TimeToString(current_m1_open,TIME_DATE|TIME_MINUTES|TIME_SECONDS));
     }
   else
     {
      datetime now=TimeCurrent();
      if(now>0 && (now-g_lastHeartbeatPrintTime)>=60)
        {
         g_lastHeartbeatPrintTime=now;
         Print("Heartbeat ",source," sym=",_Symbol,
               " offline=",IntegerToString((IsOfflineChartMode() ? 1 : 0)),
               " chart_m1=",TimeToString(current_m1_open,TIME_DATE|TIME_MINUTES|TIME_SECONDS));
        }
     }

   UpdateAll();
   ProcessScheduledSignal();
   ProcessScheduledResult();
   WindowRedraw();
   ChartRedraw();
  }

int OnInit()
  {
   g_skipUntilLossEnabled=InpEnableSkipUntilLossCycle;
   g_recentAcceptanceEnabled=InpEnableRecentAcceptanceFilter;
   g_trendFilterEnabled=InpEnableTrendFilter;
   ResetSkipCycle();
   if(IsBacktestMode())
     {
      g_testerStartTime=GetQuadranteOpenByIndex(0);
      if(g_testerStartTime<=0) g_testerStartTime=TimeCurrent();
      g_testerSummaryAnchorTime=0;
      g_testerSummaryM5Bars=-1;
     }
   const int refresh_seconds=(InpRefreshSeconds<1 ? 1 : InpRefreshSeconds);
   EventSetTimer((uint)refresh_seconds);
   Print("Quadrante MT4 init sym=",_Symbol,
         " tf=",GetTimeframeLabel(),
         " offline=",IntegerToString((IsOfflineChartMode() ? 1 : 0)),
         " refresh_s=",IntegerToString(refresh_seconds),
         " autotrading=",IntegerToString((bool)MQLInfoInteger(MQL_TRADE_ALLOWED)));
   RunRealtimeCycle("init");
   return(INIT_SUCCEEDED);
  }

void OnDeinit(const int reason)
  {
   EventKillTimer();
   if(IsBacktestMode() && InpSaveBacktestReportTxt)
      WriteBacktestReportTxt();
   if(IsBacktestMode() && InpKeepTesterUIOnFinish)
      return;
   DeleteObjectsByPrefix(InpObjectPrefix,"");
  }

void OnTick()
  {
   RunRealtimeCycle("tick");
  }

void OnChartEvent(const int id,const long &lparam,const double &dparam,const string &sparam)
  {
   if(id!=CHARTEVENT_OBJECT_CLICK) return;

   if(sparam==InpObjectPrefix+"SKIP_BTN")
     {
      g_skipUntilLossEnabled=!g_skipUntilLossEnabled;
      ResetSkipCycle();
      ObjectSetInteger(0,sparam,OBJPROP_STATE,false);
      Print("UI: skip loss = ",(g_skipUntilLossEnabled ? "ON" : "OFF")," | estado=",SkipCycleStateLabel(g_skipCycleState));
      UpdateAll();
      ChartRedraw();
      return;
     }

   if(sparam==InpObjectPrefix+"ACCEPT_BTN")
     {
      g_recentAcceptanceEnabled=!g_recentAcceptanceEnabled;
      RefreshRecentAcceptancePreview();
      ObjectSetInteger(0,sparam,OBJPROP_STATE,false);
      Print("UI: aceitacao recente = ",(g_recentAcceptanceEnabled ? "ON" : "OFF")," | min=",DoubleToString(InpRecentAcceptancePercent,1),
            "% | hit=",DoubleToString(g_lastRecentAcceptanceHitRate,1),"%");
      UpdateAll();
      ChartRedraw();
      return;
     }

   if(sparam==InpObjectPrefix+"TREND_BTN")
     {
      g_trendFilterEnabled=!g_trendFilterEnabled;
      RefreshTrendFilterPreview();
      ObjectSetInteger(0,sparam,OBJPROP_STATE,false);
      Print("UI: filtro regime = ",(g_trendFilterEnabled ? "ON" : "OFF"),
            " | ema=",IntegerToString(MathMax(2,InpTrendMAPeriod)),
            " | lookback=",IntegerToString(MathMax(5,InpTrendLookbackBars)),
            " | min_alinhadas=",IntegerToString(MathMax(1,MathMin(MathMax(5,InpTrendLookbackBars),InpTrendMinAlignedBars))),
            " | slope_min=",DoubleToString(InpTrendSlopeMinPoints,1)," pts");
      UpdateAll();
      ChartRedraw();
      return;
     }
  }

void OnTimer()
  {
   RunRealtimeCycle("timer");
  }

int start()
  {
   RunRealtimeCycle("start");
   return(0);
  }

