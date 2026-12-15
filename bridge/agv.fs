// Single-car grid with static tasks. Only the dedicated builder can install the listener.
    if(op=="agv_grid"){
        Array pts=[];
        Array roads=[];
        double dx=4.0;
        double dy=4.0;
        for(int iy=0;iy<4;iy++) {
            for(int ix=0;ix<5;ix++) {
                double ax=ix*dx;
                double ay=iy*dy;
                for (int direction=1;direction<=2;direction++) {
                    if(direction==1 && ix>=4) continue;
                    if(direction==2 && iy>=3) continue;
                    double bx=ax+(direction==1 ? dx : 0);
                    double by=ay+(direction==2 ? dy : 0);
                    Object road=Object.create("AGV::StraightPath");
                    road.name="GridPath"+string.fromNum(roads.length+1);
                    road.setProperty("StartLocation",Vec3(ax,ay,0));
                    road.setProperty("EndLocation",Vec3(bx,by,0));
                    road.setProperty("IsTwoWay",1);
                    roads.push(road);
                }
            }
        }
        for(int iy=0;iy<4;iy++) {
            for(int ix=0;ix<5;ix++) {
                Object cp=Object.create("AGV::ControlPoint");
                cp.name="Grid"+string.fromNum(ix+1)+"_"+string.fromNum(iy+1);
                cp.setProperty("Location",Vec3(ix*dx,iy*dy,0));
                pts.push(cp);
            }
        }
        function_s(roads[1],"refreshAllPathLinks");
        Array stations=[];
        for(int i=1;i<=20;i++) {
            Object cp=pts[i];
            Object q=Object.create("Queue");
            q.name="Station"+string.fromNum(i);
            q.setLocation(cp.location.x+1.5,cp.location.y+1.5,0);
            function_s(cp,"addConnection",AGV.Connections(cp,"Location").rank,q);
            stations.push(q);
        }
        TaskExecuter te=Object.create("TaskExecuter");
        te.name="GridVehicle";
        Object home=pts[1];
        function_s(home,"addConnection",-1,te);
        Object supply=Object.create("Source");
        supply.name="GridSupply";
        supply.setLocation(-2.5,1.5,0);
        supply.setProperty("ArrivalStyle",2);
        supply.setProperty("RepeatTable",0);
        supply.setProperty("ArrivalSchedule",[[0,"GridLoad",1]]);
        Object firstQueue=stations[1];
        contextdragconnection(supply,firstQueue,"A");
        treenode trip=firstQueue.labels.assert("GridDispatch");
        trip.value="Object cargo=param(1);\nif(cargo.labels[\"GridTrip\"])return 0;\ncargo.labels.assert(\"GridTrip\").value=1;\nTaskExecuter vehicle=Model.find(\"GridVehicle\");\nfor(int k=1;k<=20;k++){\n    Object point=Model.find(\"Station\"+string.fromNum(k));\n    point.labels.assert(\"MCP_AtTime\").value=-1;\n}\nTaskSequence ts=TaskSequence.create(vehicle);\nArray route=[1,2,3,4,5,10,9,8,7,12,13,14,15,20,19,18,17,16,11,6,1];\nfor(int i=1;i<route.length;i++) {\n    Object origin=Model.find(\"Station\"+string.fromNum(route[i]));\n    Object dest=Model.find(\"Station\"+string.fromNum(route[i+1]));\n    ts.addTask(TASKTYPE_LOAD,cargo,origin);\n    ts.addTask(TASKTYPE_TRAVEL,dest,NULL,TaskExecuter.ZeroEndSpeed);\n    ts.addTask(TASKTYPE_UNLOAD,cargo,dest);\n    ts.addTask(TASKTYPE_DELAY,NULL,NULL,3);\n}\nts.dispatch();";
        switch_flexscript(trip,1);
        buildnodeflexscript(trip);
        treenode binding=eventlisten(firstQueue,"OnEntry",trip,EVENT_LISTEN|EVENT_PERSIST|EVENT_PASS_THROUGH_PARAMS);
        int recorders=0;
        for(int k=1;k<=20;k++) {
            Object station=stations[k];
            treenode recorder=station.labels.assert("MCP_StopMarker");
            recorder.value="Object cargo=param(1);\nif(!cargo.labels[\"GridTrip\"])return 0;\nObject station=ownerobject(c);\nTaskExecuter vehicle=Model.find(\"GridVehicle\");\nstation.labels.assert(\"MCP_AtPoint\").value=AGV(vehicle).currentCP?.name;\nstation.labels.assert(\"MCP_AtSpeed\").value=AGV(vehicle).speed;\nstation.labels.assert(\"MCP_AtTime\").value=Model.time;";
            switch_flexscript(recorder,1);
            buildnodeflexscript(recorder);
            treenode listener=eventlisten(station,"OnEntry",recorder,EVENT_PRE_LISTEN|EVENT_PERSIST|EVENT_PASS_THROUGH_PARAMS);
            if(objectexists(listener))recorders++;
        }
        supply.labels.assert("MCP_GridSupply").value=1;
        result["recorders"]=recorders;
        result["binding"]=objectexists(binding);
        result["points"]=pts.length;
        result["roads"]=roads.length;
    }
    else if(op=="agv_status"){
        Object vehicle=Model.find("GridVehicle");
        Object supply=Model.find("GridSupply");
        if(!vehicle || !supply || !supply.find(">labels/MCP_GridSupply") || !classobject(vehicle) || classobject(vehicle).name!="TaskExecuter")
            err="not_agv_grid";
        else{
            Array cps=[];
            Array counts=[];
            Array stops=[];
            int links=0;
            int neighbors=0;
            int validPairs=0;
            int bidirectional=0;
            for(int j=1;j<=model().subnodes.length;j++){
                treenode node=model().subnodes[j];
                if(node.dataType==4 && classobject(node) && classobject(node).name=="StraightPath"){
                    Object road=node;
                    if(road.getProperty("IsTwoWay"))bidirectional++;
                }
            }
            for(int iy=1;iy<=4;iy++)for(int ix=1;ix<=5;ix++){
                Object cp=Model.find("Grid"+string.fromNum(ix)+"_"+string.fromNum(iy));
                Object station=Model.find("Station"+string.fromNum((iy-1)*5+ix));
                if(!cp || !station || !classobject(cp) || !classobject(station) || classobject(cp).name!="ControlPoint" || classobject(station).name!="Queue"){
                    err="grid_changed";break;
                }
                cps.push(cp);
                AGV.Connections attached=AGV.Connections(cp,"Location");
                if(attached.length==1 && attached[1]==station)links++;
                // Ignore labels left over from a previous replication until the current unload.
                if(station.stats.input.value>(cps.length==1 ? 1 : 0)){
                    stops.push([station.name,station.labels["MCP_AtPoint"]?.value,
                        station.labels["MCP_AtSpeed"]?.value,station.labels["MCP_AtTime"]?.value]);
                }
                counts.push([station.stats.input.value,station.stats.output.value,station.stats.content.value]);
            }
            if(err==""){
                TaskExecuter gridTE=vehicle;
                for(int i=1;i<=20;i++)for(int j=1;j<=20;j++){
                    if(i==j)continue;
                    double cost=gridTE.navigator.getCost(cps[i],cps[j],gridTE);
                    if(cost>3.99 && cost<4.01)neighbors++;
                    if(cost>0 && cost<=28.01)validPairs++;
                }
                result["unload_stops"]=stops;
                result["directed_neighbors"]=neighbors;
                result["links"]=links;
                result["routes"]=validPairs;
                result["two_way_paths"]=bidirectional;
                result["stations"]=counts;
                result["vehicle"]=[vehicle.stats.input.value,vehicle.stats.output.value,vehicle.stats.content.value];
                result["park"]=AGV(vehicle).currentCP?.name;
                result["speed"]=AGV(vehicle).speed;
            }
        }
    }
    else
