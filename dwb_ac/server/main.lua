RegisterNetEvent('dwb_ac:update', function(payload)
    PerformHttpRequest(
        "http://localhost:5555/ac/data",
        function(err, body, headers)
            if err ~= 200 and err ~= 204 then
                return
            end

            if not body or body == "" then return end





            -- change the response to json cuz holy what is this
            if body ~= [["ok"]] then
                print(body)
            end
            if body == "flag" then
                print("CHEATING by AI (server)")
            elseif body == "ok" then
            elseif body == "collected" then
            end
        end,
        "POST",
        json.encode(payload),
        { ["Content-Type"] = "application/json" }
    )
end)
