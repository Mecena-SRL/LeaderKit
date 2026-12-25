-- LeaderKit update: bottone "Controlla aggiornamenti" di Genera e Burn-in.
-- Legge l'ultima release da GitHub solo quando si preme il bottone (nessun controllo in background, nessun dato
-- inviato) e, se ce n'e' una nuova, chiede conferma e apre il download dell'installer nel browser. Non installa e
-- non esegue nulla: l'installer sostituisce l'effetto, i clip sulle timeline e i loro valori restano.
-- LK_VERSION arriva dal build. Funziona sia in LuaJIT (Fusion) sia in Lua 5.4 (test).

LK_UPDATE = (function()
  local M = {}
  local REPO = "https://github.com/Mecena-SRL/LeaderKit/releases"

  function M.platform()
    if package.config:sub(1, 1) == "\\" then return "windows" end
    local f = io.open("/System/Library/CoreServices/SystemVersion.plist", "r")
    if f then f:close(); return "mac" end
    return "linux"
  end

  -- versione dal redirect di /releases/latest: solo l'indirizzo esatto di questo progetto e solo cifre, perche'
  -- il testo finisce in un indirizzo e in un comando
  function M.parse(text)
    local a, b, c = string.match(tostring(text or ""),
      "^%s*https://github%.com/Mecena%-SRL/LeaderKit/releases/tag/v(%d+)%.(%d+)%.(%d+)%s*$")
    if not a or #a > 4 or #b > 4 or #c > 4 then return nil end
    return a .. "." .. b .. "." .. c
  end

  function M.newer(current, latest)
    local function nums(v)
      local a, b, c = string.match(tostring(v), "^(%d+)%.(%d+)%.(%d+)")
      return { tonumber(a) or 0, tonumber(b) or 0, tonumber(c) or 0 }
    end
    local x, y = nums(current), nums(latest)
    for i = 1, 3 do
      if x[i] ~= y[i] then return y[i] > x[i] end
    end
    return false
  end

  -- curl c'e' in macOS, in Windows 10+ e quasi sempre in Linux; percorso di sistema, mai la cartella corrente
  function M.command(platform)
    local args = ' -s -m 8 --proto =https -w "%{redirect_url}" ' .. REPO .. "/latest"
    if platform == "windows" then
      return (os.getenv("SystemRoot") or "C:\\Windows") .. "\\System32\\curl.exe -o NUL" .. args .. " 2>NUL"
    end
    -- Resolve per Linux imposta librerie sue, che curl non deve caricare
    local pre = platform == "linux" and "env -u LD_LIBRARY_PATH " or ""
    return pre .. "/usr/bin/curl -o /dev/null" .. args .. " 2>/dev/null"
  end

  function M.latest(platform)
    local out = nil
    pcall(function()
      local p = io.popen(M.command(platform), "r")
      if p then out = p:read("*a"); p:close() end
    end)
    return M.parse(out)
  end

  function M.url(platform, v)
    local file = ({ mac = ".dmg", windows = "-windows-setup.exe", linux = "-linux.run" })[platform]
    return REPO .. "/download/v" .. v .. "/LeaderKit-" .. v .. file
  end

  function M.open(platform, url)
    if platform == "windows" then os.execute('start "" "' .. url .. '"')
    elseif platform == "mac" then os.execute("/usr/bin/open '" .. url .. "'")
    else os.execute("env -u LD_LIBRARY_PATH xdg-open '" .. url .. "' >/dev/null 2>&1 &") end
  end

  local function ask(c, text)
    local ok, res = pcall(function()
      return c:AskUser("LeaderKit - Aggiornamenti", { { "Esito", "Text", Default = text, Lines = 9, Wrap = true } })
    end)
    return ok and res ~= nil
  end

  function M.run(c, platform)
    platform = platform or M.platform()
    local v = M.latest(platform)
    if not v then
      if ask(c, "Non riesco a leggere l'ultima versione (rete assente o GitHub non raggiungibile).\n\n"
          .. "Premi OK per aprire la pagina dei download nel browser.") then M.open(platform, REPO .. "/latest") end
      return "error"
    end
    if not M.newer(LK_VERSION, v) then
      ask(c, "LeaderKit " .. LK_VERSION .. ": hai l'ultima versione.")
      return "current"
    end
    if not ask(c, "Nuova versione: LeaderKit " .. v .. " (questo clip: " .. LK_VERSION .. ").\n\n"
        .. "Premi OK per scaricare l'installer, poi chiudi Resolve e aprilo.\n\n"
        .. "I clip gia' sulle timeline e i valori che hai inserito restano come sono: per il pannello nuovo trascina "
        .. "un blocco nuovo dagli effetti.") then return "cancel" end
    M.open(platform, M.url(platform, v))
    return "download"
  end

  return M
end)()
