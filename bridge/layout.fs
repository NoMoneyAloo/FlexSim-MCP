    if(op=="layout_read" || op=="layout_set" || op=="guideway_create"){
        int reading=op=="layout_read";
        int makingPath=op=="guideway_create";
        if(!reading && Model.time!=0)err="reset_required";
        Array entries=[];
        if(reading)entries=req["names"];
        else entries=req["items"];
        Array placementTargets=[];
        Array layoutNames=[];
        Array positions=[];
        if(entries.length<1 || entries.length>32)err="invalid_count";
        for(int i=1;err=="" && i<=entries.length;i++){
            string objectName="";
            string requiredKind="";
            if(reading)objectName=entries[i];
            else{
                Map config=entries[i];
                objectName=config["name"];
                if(!makingPath)requiredKind=config["object_type"];
            }
            if(!objectName.length || objectName=="Tools" || objectName=="FlexsimModelFloor")err="unsupported_object";
            for(int u=1;u<=layoutNames.length;u++)if(layoutNames[u]==objectName)err="duplicate_name";
            layoutNames.push(objectName);
            Object foundItem=NULL;
            for(int j=1;j<=model().subnodes.length;j++){
                treenode entryNode=model().subnodes[j];
                if(entryNode.name!=objectName)continue;
                if(makingPath){err="duplicate_name";break;}
                if(foundItem || entryNode.dataType!=4){err="ambiguous_name";break;}
                foundItem=entryNode;
            }
            if(err!="")break;
            if(!makingPath){
                if(!foundItem || !classobject(foundItem)){err="not_found";break;}
                if(!reading){
                    if(requiredKind!="Rack" && requiredKind!="FloorStorage" && requiredKind!="TaskExecuter"
                        && requiredKind!="Elevator" && requiredKind!="BasicFR" && requiredKind!="VisualTool" && requiredKind!="BasicTE"){
                        err="unsupported_object";break;
                    }
                    if(classobject(foundItem).name!=requiredKind){err="object_changed";break;}
                    Map inputSpec=entries[i];
                    int stores=requiredKind=="Rack" || requiredKind=="FloorStorage";
                    if(stores && inputSpec.find("size")){err="use_storage_grid";break;}
                    if(inputSpec.find("storage")){
                        if(!stores){err="unsupported_object";break;}
                        Map gridSpec=inputSpec["storage"];
                        if(!gridSpec["confirm_empty_regrid"]){err="confirmation_required";break;}
                        if(requiredKind!="Rack" && (gridSpec.find("depth") || gridSpec.find("slots_per_bay"))){err="unsupported_object";break;}
                        if(foundItem.subnodes.length){err="storage_not_empty";break;}
                        Storage.Object bins=foundItem;
                        for(int b=1;b<=bins.bays.length && err=="";b++){
                            Storage.Bay bay=bins.bays[b];
                            for(int l=1;l<=bay.levels.length;l++){
                                Storage.Level tier=bay.levels[l];
                                for(int u=1;u<=tier.slots.length;u++){
                                    Storage.Slot slot=tier.slots[u];
                                    if(slot.slotItems.length){err="storage_not_empty";break;}
                                }
                            }
                        }
                    }
                }
                placementTargets.push(foundItem);
            }
        }
        Object lastRoad=NULL;
        for(int i=1;err=="" && i<=entries.length;i++){
            if(makingPath){
                Map seg=entries[i];
                Array p0=seg["start"];
                Array p1=seg["end"];
                lastRoad=Object.create("AGV::StraightPath");
                if(!lastRoad){err="create_failed";break;}
                lastRoad.name=layoutNames[i];
                if(lastRoad.name!=layoutNames[i]){err="verification_failed";break;}
                lastRoad.setProperty("StartLocation",Vec3(p0[1],p0[2],p0[3]));
                lastRoad.setProperty("EndLocation",Vec3(p1[1],p1[2],p1[3]));
                lastRoad.setProperty("IsTwoWay",1);
                continue;
            }
            Object part=placementTargets[i];
            if(!reading){
                Map spec=entries[i];
                Array xyz=spec["bottom_center"];
                if(spec.find("storage")){
                    Map gridConfig=spec["storage"];
                    if(gridConfig.find("depth"))part.setSize(part.size.x,gridConfig["depth"],part.size.z);
                    int slotsPerBay=1;
                    if(gridConfig.find("slots_per_bay"))slotsPerBay=gridConfig["slots_per_bay"];
                    part.setProperty("SlotsPerBay",slotsPerBay);
                    part.setProperty("NumBays",gridConfig["bays"]);
                    part.setProperty("NumLevels",gridConfig["levels"]);
                    part.setProperty("BaySize",gridConfig["bay_size"]);
                    part.setProperty("LevelSize",gridConfig["level_size"]);
                }
                if(spec.find("size")){
                    Array dims=spec["size"];
                    part.setSize(dims[1],dims[2],dims[3]);
                }
                if(spec.find("rgb")){
                    Array rgb=spec["rgb"];
                    part.color=Color(rgb[1],rgb[2],rgb[3]);
                }
                part.setLocation(xyz[1],xyz[2],xyz[3],0.5,0.5,0);
                part.resetPosition.set();
            }else{
                Map pose;
                pose["name"]=part.name;
                pose["type"]=classobject(part).name;
                if(classobject(part)==library().find("AGV/StraightPath")){
                    Vec3 startXYZ=part.getProperty("StartLocation");
                    Vec3 endXYZ=part.getProperty("EndLocation");
                    pose["start"]=[startXYZ.x,startXYZ.y,startXYZ.z];
                    pose["end"]=[endXYZ.x,endXYZ.y,endXYZ.z];
                    pose["two_way"]=part.getProperty("IsTwoWay");
                }else{
                    Vec3 bottom=part.getLocation(0.5,0.5,0);
                    pose["bottom_center"]=[bottom.x,bottom.y,bottom.z];
                    pose["size"]=[part.size.x,part.size.y,part.size.z];
                    pose["rgb"]=[part.color.r,part.color.g,part.color.b];
                    pose["reset"]=part.resetPosition ? 1 : 0;
                    if(classobject(part).name=="Rack" || classobject(part).name=="FloorStorage"){
                        pose["grid"]=[part.getProperty("NumBays"),part.getProperty("NumLevels"),part.getProperty("SlotsPerBay"),part.getProperty("BaySize"),part.getProperty("LevelSize")];
                    }
                }
                positions.push(pose);
            }
        }
        if(makingPath && lastRoad)function_s(lastRoad,"refreshAllPathLinks");
        if(reading)result["items"]=positions;
    }
    else
