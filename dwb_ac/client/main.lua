local AC_MODE = "collect"

local LABEL_NOCLIP = 0
local LABEL_AIMBOT = 0

local lastPitch = nil
local lastHeading = nil


function rotationToDirection(rot)
    local radZ = math.rad(rot.z)
    local radX = math.rad(rot.x)
    local cosX = math.cos(radX)

    local dir = vector3(
        -math.sin(radZ) * cosX,
        math.cos(radZ) * cosX,
        math.sin(radX)
    )

    return dir
end

function vecLength(v)
    return math.sqrt(v.x * v.x + v.y * v.y + v.z * v.z)
end

function ACPrint(msg)
    TriggerEvent("chat:addMessage", {
        args = { "^3[AC]^7 " .. msg }
    })
end

function angleBetween(a, b)
    local dot = a.x * b.x + a.y * b.y + a.z * b.z
    local magA = math.sqrt(a.x * a.x + a.y * a.y + a.z * a.z)
    local magB = math.sqrt(b.x * b.x + b.y * b.y + b.z * b.z)
    if magA == 0 or magB == 0 then return 0 end
    local cos = dot / (magA * magB)
    cos = math.min(1.0, math.max(-1.0, cos))
    return math.deg(math.acos(cos))
end

RegisterCommand("ac_mode", function(source, args)
    local mode = args[1]
    if mode ~= "detect" and mode ~= "collect" then
        ACPrint("Usage: /ac_mode detect|collect")
        return
    end
    AC_MODE = mode
    ACPrint("Mode set to ^2" .. AC_MODE .. "^7")
end, false)



RegisterCommand("ac_label", function(source, args)
    if #args < 2 then
        ACPrint("Usage: /ac_label noclip|aimbot 0|1")
        return
    end

    local what = string.lower(args[1])
    local val = tonumber(args[2])

    if (val ~= 0 and val ~= 1) then
        ACPrint("Label value must be 0 or 1")
        return
    end

    if what == "noclip" then
        LABEL_NOCLIP = val
        ACPrint("label_noclip set to ^2" .. val .. "^7")
    elseif what == "aimbot" then
        LABEL_AIMBOT = val
        ACPrint("label_aimbot set to ^2" .. val .. "^7")
    end
end, false)

Citizen.CreateThread(function()
    while true do
        Citizen.Wait(0)
        local ped = PlayerPedId()
        if not DoesEntityExist(ped) then
            goto continue
        end

        local coords = GetEntityCoords(ped)
        local vel = GetEntityVelocity(ped)

        local pitch = GetGameplayCamRelativePitch()
        local heading = GetGameplayCamRelativeHeading()

        if lastPitch == nil then
            lastPitch = pitch
        end
        if lastHeading == nil then
            lastHeading = heading
        end

        local pitchDelta = math.abs(pitch - lastPitch)
        local headingDelta = math.abs(heading - lastHeading)

        lastPitch = pitch
        lastHeading = heading

        local camCoords = GetGameplayCamCoord()
        local camRot = GetGameplayCamRot(2)
        local dir = rotationToDirection(camRot)
        local rayDist = 300.0

        local dest = camCoords + (dir * rayDist)

        local rayHandle = StartShapeTestRay(
            camCoords.x, camCoords.y, camCoords.z,
            dest.x, dest.y, dest.z,
            -1,
            ped,
            7
        )

        local _, hit, hitCoords, _, hitEntity = GetShapeTestResult(rayHandle)
        local targetDist = 9999.0
        if hit == 1 then
            targetDist = #(coords - hitCoords)
        end

        local speed = vecLength(vel)
        local height = GetEntityHeightAboveGround(ped)
        local isFalling = IsPedFalling(ped)
        local isNoClipState = (not isFalling) and (height > 3.0 and speed > 15.0)

        local isShooting = IsPedShooting(ped)



        local isFreeAiming = IsPlayerFreeAiming(PlayerId())
        local payload = {
            player = GetPlayerServerId(PlayerId()),
            x = coords.x,
            y = coords.y,
            z = coords.z,
            vx = vel.x,
            vy = vel.y,
            vz = vel.z,
            pitchDelta = pitchDelta,
            headingDelta = headingDelta,
            targetDist = targetDist,
            isShooting = isShooting,
            isNoClipState = isNoClipState,
            isFreeAiming = isFreeAiming,
            timestamp = GetGameTimer()
        }

        local camPos = GetGameplayCamCoord()
        local camRot = GetGameplayCamRot(2)
        local camDir = rotationToDirection(camRot)



        local shotAngleToTarget = 0.0

        if isShooting and hit == 1 then
            local toTarget = vec3(hitCoords.x - camPos.x, hitCoords.y - camPos.y, hitCoords.z - camPos.z)
            shotAngleToTarget = angleBetween(camDir, toTarget)
        end

        payload.shotAngleToTarget = shotAngleToTarget

        if AC_MODE == "collect" then
            payload.label_noclip = LABEL_NOCLIP
            payload.label_aimbot = LABEL_AIMBOT
        end

        if AC_MODE == "collect" and isShooting then
            TriggerServerEvent('dwb_ac:update', payload)
        elseif AC_MODE == "detect" and isShooting then
            TriggerServerEvent('dwb_ac:update', payload)
        end





        ::continue::
    end
end)
