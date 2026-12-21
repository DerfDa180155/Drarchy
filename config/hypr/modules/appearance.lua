--------------------
---- APPEARANCE ----
--------------------

local colors = require("theme.colors")

local function border_color(color, opacity)
    if #color == 6 then
        color = color .. opacity
    end
    return "rgba(" .. color .. ")"
end

hl.config({
    general = {
        gaps_in  = 5,
        gaps_out = 20,

        border_size = 2,

        col = {
            active_border = { 
                colors = {
                    border_color(colors.primary, "ee"),
                    border_color(colors.secondary, "ee")
                },
                angle = 45 
            },
            
            inactive_border = border_color(colors.border_inactive, "aa"),
        },

        resize_on_border = false,

        allow_tearing = false,
    },

    decoration = {
        rounding       = 10,
        rounding_power = 2,

        active_opacity   = 1.0,
        inactive_opacity = 1.0,

        shadow = {
            enabled      = true,
            range        = 4,
            render_power = 3,
            color        = 0xee1a1a1a,
        },

        blur = {
            enabled   = true,
            size      = 3,
            passes    = 1,
            vibrancy  = 0.1696,
        },
    },
})
