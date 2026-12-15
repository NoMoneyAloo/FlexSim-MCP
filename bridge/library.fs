    if(op=="library"){
        string filterGroup=req["group"];
        int libOffset=req["offset"];
        int libLimit=req["limit"];
        Array libGroups=["root"];
        Array libNodes=[library()];
        Array libClasses=[];
        int libTotal=0;
        if(libOffset<0 || libLimit<1 || libLimit>100)err="invalid_page";
        else{
            // Descend only through folders. Object data and behavior are never traversed.
            for(int gi=1;gi<=libNodes.length;gi++){
                treenode libParent=libNodes[gi];
                string libGroup=libGroups[gi];
                for(int ci=1;ci<=libParent.subnodes.length;ci++){
                    treenode libChild=libParent.subnodes[ci];
                    if(libChild.dataType==0 && libChild.subnodes.length){
                        string childGroup=libChild.name;
                        if(gi!=1)childGroup=libGroup+"/"+childGroup;
                        libGroups.push(childGroup);
                        libNodes.push(libChild);
                    }
                    else if(libChild.dataType==4 && (filterGroup=="" || filterGroup==libGroup)){
                        libTotal++;
                        if(libTotal<=libOffset || libClasses.length>=libLimit)continue;
                        Map libItem;
                        libItem["group"]=libGroup;
                        libItem["name"]=libChild.name;
                        libItem["path"]=libChild.getPath();
                        libClasses.push(libItem);
                    }
                }
            }
            result["classes"]=libClasses;
            result["groups"]=libGroups;
            result["total"]=libTotal;
            result["offset"]=libOffset;
            result["limit"]=libLimit;
        }
    }
    else
