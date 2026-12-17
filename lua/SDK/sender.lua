svs.on("field.enter", function(e)
    svs.message.send("local.receiver", "map", tostring(e.map))
end)
