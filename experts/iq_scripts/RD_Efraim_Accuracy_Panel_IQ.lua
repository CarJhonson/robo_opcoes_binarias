-- RD Acertividade % (painel separado para IQ Option)
-- A ACERTIVIDADE e a LINHA VERDE (0 a 100).
-- Os numeros ao lado do nome (1,hl2,34,5,...) sao so PARAMETROS, nao o placar.
--
-- Dica: arraste a borda do painel para CIMA para ver a escala 0-100.
-- Passe o mouse sobre a linha verde: a IQ mostra o valor atual (ex.: 58.3).

instrument {
    name       = 'ACERTIVIDADE %',
    short_name = 'ACERT_%',
    overlay    = false,
    icon       = "indicators:ADX"
}

MaFast_period = input(1,  "Ma Fast", input.integer, 1, 1000, 1)
MaValue       = input(5,  "Preco MA", input.string_selection, inputs.titles)
MaSlow_period = input(34, "Ma Slow", input.integer, 1, 1000, 1)
Signal_period = input(5,  "Signal", input.integer, 1, 1000, 1)
AccLookback   = input(500, "Barras do placar", input.integer, 50, 5000, 10)

input_group {
    "Filtro",
    use_fib50 = input { default = true, type = input.boolean, name = "Exigir correcao 50%" },
    fib_pct   = input { default = 50,   type = input.integer, name = "Correcao %", min = 1, max = 100 }
}

input_group {
    "Cores",
    acc_color  = input { default = "#00E676", type = input.color },
    line50     = input { default = "#9E9E9E", type = input.color },
    line60     = input { default = "#40C4FF", type = input.color }
}

titleValue = inputs[MaValue]
smaFast = sma(titleValue, MaFast_period)
smaSlow = sma(titleValue, MaSlow_period)
buffer1 = smaFast - smaSlow
buffer2 = wma(buffer1, Signal_period)

buyArrow  = conditional(buffer1 > buffer2 and buffer1[1] < buffer2[1])
sellArrow = conditional(buffer1 < buffer2 and buffer1[1] > buffer2[1])
bullR = conditional((close[1] < open[1]) and (close > open) and (close > high[1]))
bearD = conditional((close[1] > open[1]) and (close < open) and (close < low[1]))
confCall = conditional(buyArrow and bullR)
confPut  = conditional(sellArrow and bearD)

sig_fib = low[1] + (high[1] - low[1]) * (fib_pct / 100.0)
touch50_call = conditional(low  <= sig_fib)
touch50_put  = conditional(high >= sig_fib)

if use_fib50 then
    entryCall = conditional(confCall[1] and touch50_call)
    entryPut  = conditional(confPut[1] and touch50_put)
    entry_px  = sig_fib
else
    entryCall = conditional(confCall[1])
    entryPut  = conditional(confPut[1])
    entry_px  = open
end

isWin  = conditional((entryCall and close > entry_px) or (entryPut and close < entry_px))
isLoss = conditional((entryCall and close < entry_px) or (entryPut and close > entry_px))

-- 1 = win, 0 = loss, nulo nos candles sem trade (para sma so olhar trades)
-- Usamos flag 1/0 em todo candle + contagem de trades
win_flag   = iff(isWin, 1, 0)
loss_flag  = iff(isLoss, 1, 0)
trade_flag = iff(isWin or isLoss, 1, 0)

-- Soma na janela (SMA * N) — estavel na IQ, sem make_series
sum_wins   = sma(win_flag, AccLookback) * AccLookback
sum_losses = sma(loss_flag, AccLookback) * AccLookback
sum_trades = sum_wins + sum_losses

-- ACERTIVIDADE em % (0-100). Sem trades ainda = linha em 0.
acertividade = iff(sum_trades > 0, (sum_wins / sum_trades) * 100, 0)

-- So plota a % (escala limpa 0-100). NAO misturar com Wins/Losses.
plot(acertividade, "ACERTIVIDADE_%", acc_color, 3)

hline(0,   "0",   line50)
hline(50,  "50%", line50)
hline(60,  "60%", line60)
hline(100, "100", line50)
