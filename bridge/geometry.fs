    if(op=="storage_contents"){
        int invOffset=req["offset"];
        int invLimit=req["limit"];
        int invTotal=0;
        int invBudget=200000;
        Array invRows=[];
        if(!obj || !targetName.length || !classobject(obj)
            || (classobject(obj)!=library().find("warehousing/Rack")
                && classobject(obj)!=library().find("warehousing/FloorStorage")))err="unsupported_object";
        else if(invOffset<0 || invLimit<1 || invLimit>100)err="invalid_page";
        else{
            Storage.Object invRack=obj;
            for(int ib=1;err=="" && ib<=invRack.bays.length;ib++){
                if(!invBudget){err="scan_limit";break;}
                invBudget--;
                Storage.Bay invBay=invRack.bays[ib];
                for(int il=1;err=="" && il<=invBay.levels.length;il++){
                    if(!invBudget){err="scan_limit";break;}
                    invBudget--;
                    Storage.Level invLevel=invBay.levels[il];
                    for(int islot=1;islot<=invLevel.slots.length;islot++){
                        if(!invBudget){err="scan_limit";break;}
                        invBudget--;
                        Storage.Slot invSlot=invLevel.slots[islot];
                        int invEntries=invSlot.slotItems.length;
                        if(invEntries>invBudget){err="scan_limit";break;}
                        invBudget-=invEntries;
                        for(int ir=1;ir<=invEntries;ir++){
                            invTotal++;
                            if(invTotal<=invOffset || invRows.length>=invLimit)continue;
                            Storage.Slot.Item invRecord=invSlot.slotItems[ir];
                            Map invRow;
                            invRow["bay"]=ib;
                            invRow["level"]=il;
                            invRow["slot"]=islot;
                            invRow["rank"]=ir;
                            invRow["item_name"]=nullvar;
                            invRow["status"]="unresolved";
                            // Both accessors materialize virtual items. Never call either on those records.
                            if(invRecord.isVirtual)invRow["status"]="virtual";
                            else{
                                Object invObject=invRecord.item;
                                if(invObject){
                                    Storage.Item invData=invRecord.storageItem;
                                    if(invData.currentSlot==invSlot && invObject.up==obj){
                                        invRow["status"]="stored";
                                        invRow["item_name"]=invObject.name;
                                    }else if(invData.assignedSlot==invSlot && invData.currentSlot!=invSlot){
                                        invRow["status"]="assigned";
                                        invRow["item_name"]=invObject.name;
                                    }
                                }
                            }
                            invRows.push(invRow);
                        }
                    }
                }
            }
            if(err==""){
                result["name"]=obj.name;
                result["type"]=kind;
                result["items"]=invRows;
                result["total"]=invTotal;
            }
        }
    }
    else if(op=="geometry"){
        int geoOffset=req["offset"];
        int geoLimit=req["limit"];
        int geoTotal=0;
        int geoBudget=200000;
        Array geoItems=[];
        if(geoOffset<0 || geoLimit<1 || geoLimit>100)err="invalid_page";
        result["length_unit"]=getmodelunit(LENGTH_NAME);
        result["meters_per_unit"]=getmodelunit(LENGTH_MULTIPLE);
        for(int gi=1;err=="" && gi<=model().subnodes.length;gi++){
            treenode geoNode=model().subnodes[gi];
            if(geoNode==toolsRoot || geoNode.name=="FlexsimModelFloor" || geoNode.dataType!=4)continue;
            if(targetName!="" && targetName!=geoNode.name)continue;
            geoTotal++;
            if(geoTotal<=geoOffset || geoItems.length>=geoLimit)continue;
            Object geoObj=geoNode;
            treenode geoClass=classobject(geoObj);
            Map geoRow;
            geoRow["name"]=geoObj.name;
            geoRow["path"]=geoObj.getPath();
            geoRow["type"]="Unknown";
            if(geoClass)geoRow["type"]=geoClass.name;
            Vec3 geoPos=geoObj.location;
            Vec3 geoDim=geoObj.size;
            Vec3 geoRot=geoObj.rotation;
            geoRow["position"]=[geoPos.x,geoPos.y,geoPos.z];
            geoRow["size"]=[geoDim.x,geoDim.y,geoDim.z];
            geoRow["rotation"]=[geoRot.x,geoRot.y,geoRot.z];
            // The top-level parent is the model. Get native transformed corners
            // instead of inferring a pivot, Euler order or world-axis direction.
            Array geoCorners=[];
            for(int gx=0;gx<=1;gx++){
                for(int gy=0;gy<=1;gy++){
                    for(int gz=0;gz<=1;gz++){
                        Vec3 geoPoint=geoObj.getLocation(gx,gy,gz);
                        geoCorners.push([geoPoint.x,geoPoint.y,geoPoint.z]);
                    }
                }
            }
            geoRow["corners"]=geoCorners;
            Vec3 geoCenter=geoObj.getLocation(0.5,0.5,0.5);
            Vec3 geoBottom=geoObj.getLocation(0.5,0.5,0);
            geoRow["center"]=[geoCenter.x,geoCenter.y,geoCenter.z];
            geoRow["bottom_center"]=[geoBottom.x,geoBottom.y,geoBottom.z];
            if(geoClass && (geoClass==library().find("warehousing/Rack")
                    || geoClass==library().find("warehousing/FloorStorage"))){
                Storage.Object geoRack=geoObj;
                int geoBays=geoRack.bays.length;
                int geoLevels=-1;
                int geoPerLevel=-1;
                int geoSlots=0;
                int geoStorable=0;
                int geoAssigned=0;
                Map geoStorage;
                geoStorage["bays"]=geoBays;
                // Bound total traversal per page, and never return partial counts.
                for(int gb=1;geoBudget>0 && gb<=geoBays;gb++){
                    geoBudget--;
                    Storage.Bay geoBay=geoRack.bays[gb];
                    int geoNumLevels=geoBay.levels.length;
                    if(gb==1)geoLevels=geoNumLevels;
                    else if(geoLevels!=geoNumLevels)geoLevels=-1;
                    for(int gl=1;geoBudget>0 && gl<=geoNumLevels;gl++){
                        geoBudget--;
                        Storage.Level geoLevel=geoBay.levels[gl];
                        int geoNumSlots=geoLevel.slots.length;
                        if(gb==1 && gl==1)geoPerLevel=geoNumSlots;
                        else if(geoPerLevel!=geoNumSlots)geoPerLevel=-1;
                        for(int gs=1;geoBudget>0 && gs<=geoNumSlots;gs++){
                            geoBudget--;
                            Storage.Slot geoSlot=geoLevel.slots[gs];
                            if(!geoSlots){
                                Vec3 geoFirst=geoSlot.size;
                                geoStorage["first_slot_size"]=[geoFirst.x,geoFirst.y,geoFirst.z];
                            }
                            geoSlots++;
                            geoStorable+=geoSlot.isStorable;
                            geoAssigned+=geoSlot.slotItems.length;
                        }
                    }
                }
                if(!geoBudget)geoStorage["status"]="scan_limit";
                else{
                    geoStorage["status"]="ok";
                    if(geoLevels>=0)geoStorage["levels"]=geoLevels;
                    if(geoPerLevel>=0)geoStorage["slots_per_level"]=geoPerLevel;
                    geoStorage["slots"]=geoSlots;
                    geoStorage["storable_slots"]=geoStorable;
                    geoStorage["slot_items"]=geoAssigned;
                    geoStorage["children"]=geoObj.subnodes.length;
                }
                geoRow["storage"]=geoStorage;
            }
            geoItems.push(geoRow);
        }
        if(err=="" && targetName!="" && geoTotal!=1)err=geoTotal ? "ambiguous_name" : "not_found";
        result["items"]=geoItems;
        result["total"]=geoTotal;
    }
    else
