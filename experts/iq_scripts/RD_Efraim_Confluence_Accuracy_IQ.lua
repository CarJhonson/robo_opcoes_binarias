-- RD Efraim Confluence + Acertividade (IQ Option / Quadcode Script)
-- Overlay: seta MA + bolinha R/D + filtro 50% + marqueadores W/L
-- Painel: acertividade acumulada (%)
--
-- Como instalar na IQ:
-- 1) Chart Analysis -> Scripts -> Import script (ou Add manually)
-- 2) Selecione este .lua -> Save -> botao + (add to chart)
-- 3) Devem aparecer sinais no preco + painel "RD Acc %" abaixo
--
-- Se a plataforma reclamar de 2 instruments, importe tambem o arquivo
-- RD_Efraim_Accuracy_Panel_IQ.lua (so o painel) separadamente.
--
-- Entrada: confluencia no candle do sinal; resultado na PROXIMA vela
-- (expiracao = 1 candle do timeframe do grafico)

--------------------------------------------------------------------
-- INSTRUMENTO 1: OVERLAY (sinais)
--------------------------------------------------------------------
instrument {
    name       = 'RD Efraim Confluencia',
    short_name = 'RD Conf',
    overlay    = true
}

MaFast_period = input(1,  "Ma Fast period", input.integer, 1, 1000, 1)
MaValue       = input(5,  "Ma Value",       input.string_selection, inputs.titles)
MaSlow_period = input(34, "Ma Slow period", input.integer, 1, 1000, 1)
Signal_period = input(5,  "Signal period",  input.integer, 1, 1000, 1)

input_group {
    "Confluencia",
    use_fib50       = input { default = true,  type = input.boolean, name = "Exigir correcao 50%" },
    fib_pct         = input { default = 50,    type = input.integer, name = "Correcao %", min = 1, max = 100 },
    show_components = input { default = true,  type = input.boolean, name = "Mostrar seta/R-D avulsos" },
    show_wl         = input { default = true,  type = input.boolean, name = "Mostrar W/L no grafico" }
}

input_group {
    "Compra",
    colorBuy   = input { default = "yellow", type = input.color },
    visibleBuy = input { default = true, type = input.plot_visibility }
}

input_group {
    "Venda",
    colorSell   = input { default = "blue", type = input.color },
    visibleSell = input { default = true, type = input.plot_visibility }
}

input_group {
    "Bolinha R/D",
    call_color = input { default = "#49cd84", type = input.color },
    put_color  = input { default = "#e46cac", type = input.color }
}

input_group {
    "Resultado",
    win_color  = input { default = "#00E676", type = input.color },
    loss_color = input { default = "#FF5252", type = input.color }
}

local titleValue = inputs[MaValue]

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

-- Nivel 50% do candle do SINAL = candle [1] quando estamos na vela de entrada
sig_fib_level = low[1] + (high[1] - low[1]) * (fib_pct / 100.0)
touch50_call = conditional(low  <= sig_fib_level)
touch50_put  = conditional(high >= sig_fib_level)

if use_fib50 then
    entryCall = conditional(confCall[1] and touch50_call)
    entryPut  = conditional(confPut[1] and touch50_put)
    entry_px  = sig_fib_level
else
    entryCall = conditional(confCall[1])
    entryPut  = conditional(confPut[1])
    entry_px  = open
end

winCall  = conditional(entryCall and close > entry_px)
lossCall = conditional(entryCall and close < entry_px)
winPut   = conditional(entryPut  and close < entry_px)
lossPut  = conditional(entryPut  and close > entry_px)

isWin  = conditional(winCall or winPut)
isLoss = conditional(lossCall or lossPut)

-- Componentes avulsos (seta / R / D)
if show_components then
    if visibleBuy then
        plot_shape(buyArrow, "Seta CALL", shape_style.triangleup, shape_size.large,
                   colorBuy, shape_location.belowbar, 0, "", colorBuy)
    end
    if visibleSell then
        plot_shape(sellArrow, "Seta PUT", shape_style.triangledown, shape_size.large,
                   colorSell, shape_location.abovebar, 0, "", colorSell)
    end
    plot_shape(bullR, "Bolinha R", shape_style.circle, shape_size.huge,
               call_color, shape_location.belowbar, 0, "R", call_color)
    plot_shape(bearD, "Bolinha D", shape_style.circle, shape_size.huge,
               put_color, shape_location.abovebar, 0, "D", put_color)
end

-- Confluencia seta + letra (candle do sinal)
plot_shape(confCall, "Conf CALL", shape_style.triangleup, shape_size.huge,
           colorBuy, shape_location.belowbar, 0, "C", colorBuy)
plot_shape(confPut, "Conf PUT", shape_style.triangledown, shape_size.huge,
           colorSell, shape_location.abovebar, 0, "C", colorSell)

-- Entrada validada (vela seguinte, com 50% se ligado)
plot_shape(entryCall, "Entrada CALL", shape_style.circle, shape_size.normal,
           colorBuy, shape_location.belowbar, 0, "IN", colorBuy)
plot_shape(entryPut, "Entrada PUT", shape_style.circle, shape_size.normal,
           colorSell, shape_location.abovebar, 0, "IN", colorSell)

if show_wl then
    plot_shape(isWin,  "WIN",  shape_style.circle, shape_size.small,
               win_color,  shape_location.belowbar, 0, "W", win_color)
    plot_shape(isLoss, "LOSS", shape_style.circle, shape_size.small,
               loss_color, shape_location.abovebar, 0, "L", loss_color)
end

--------------------------------------------------------------------
-- INSTRUMENTO 2: PAINEL DE ACERTIVIDADE (so a % 0-100)
--------------------------------------------------------------------
instrument {
    name       = 'ACERTIVIDADE %',
    short_name = 'ACERT_%',
    overlay    = false,
    icon       = "indicators:ADX"
}

AccLookback = input(500, "Barras do placar", input.integer, 50, 5000, 10)

_title2 = inputs[MaValue]
_smaF = sma(_title2, MaFast_period)
_smaS = sma(_title2, MaSlow_period)
_b1 = _smaF - _smaS
_b2 = wma(_b1, Signal_period)

_buyA  = conditional(_b1 > _b2 and _b1[1] < _b2[1])
_sellA = conditional(_b1 < _b2 and _b1[1] > _b2[1])
_R = conditional((close[1] < open[1]) and (close > open) and (close > high[1]))
_D = conditional((close[1] > open[1]) and (close < open) and (close < low[1]))
_confC = conditional(_buyA and _R)
_confP = conditional(_sellA and _D)

_sigFib = low[1] + (high[1] - low[1]) * (fib_pct / 100.0)
_t50c = conditional(low  <= _sigFib)
_t50p = conditional(high >= _sigFib)

if use_fib50 then
    _eC = conditional(_confC[1] and _t50c)
    _eP = conditional(_confP[1] and _t50p)
    _ep = _sigFib
else
    _eC = conditional(_confC[1])
    _eP = conditional(_confP[1])
    _ep = open
end

_win  = conditional((_eC and close > _ep) or (_eP and close < _ep))
_loss = conditional((_eC and close < _ep) or (_eP and close > _ep))

win_flag  = iff(_win, 1, 0)
loss_flag = iff(_loss, 1, 0)

sum_wins   = sma(win_flag, AccLookback) * AccLookback
sum_losses = sma(loss_flag, AccLookback) * AccLookback
sum_trades = sum_wins + sum_losses
acertividade = iff(sum_trades > 0, (sum_wins / sum_trades) * 100, 0)

plot(acertividade, "ACERTIVIDADE_%", "#00E676", 3)
hline(0,   "0",   "gray")
hline(50,  "50%", "gray")
hline(60,  "60%", "#40C4FF")
hline(100, "100", "gray")
