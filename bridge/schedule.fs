// Source arrival table
    if(op=="get_schedule" || op=="set_schedule" || op=="arrival_mode"){
        if(!obj || kind!="Source")err="source_required";
        else{
            Array oldRows=obj.getProperty("ArrivalSchedule");
            int oldMode=obj.getProperty("ArrivalStyle");
            int oldRepeat=obj.getProperty("RepeatTable");
            if(op!="get_schedule"){
                if(Model.time!=0)err="reset_required";
                else if(obj.labels["MCP_SourceExit"] || obj.labels["MCP_GridSupply"])err="managed_schedule";
                else if(JSON.stringify([oldMode,oldRepeat,oldRows])!=JSON.stringify(req["prior"]))err="schedule_changed";
                else if(op=="arrival_mode"){
                    int style=req["mode"];
                    if(style!=1 && style!=2)err="invalid_mode";
                    else obj.setProperty("ArrivalStyle",style);
                }else{
                    Array plan=req["schedule"];
                    if(!plan.length || plan.length>100)err="invalid_schedule";
                    for(int j=1;j<=oldRows.length;j++){
                        Array oldRow=oldRows[j];
                        if(oldRow.length!=3)err="extended_schedule";
                    }
                    if(err==""){
                        obj.setProperty("ArrivalStyle",2);
                        obj.setProperty("RepeatTable",0);
                        obj.setProperty("ArrivalSchedule",plan);
                    }
                }
            }
            if(err==""){
                result["mode"]=obj.getProperty("ArrivalStyle");
                result["mode_name"]=obj.getProperty("ArrivalStyle",GET_PROPERTY_FLAG_STRING);
                result["repeat"]=obj.getProperty("RepeatTable");
                result["schedule"]=obj.getProperty("ArrivalSchedule");
            }
        }
    }
    else
