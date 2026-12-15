// Fixed model programs below. All incoming product values are table cells.
    if(op=="job_shop"){
        Array routes=req["routes"];
        int numJobs=routes.length;
        int numStations=req["stations"];
        int width=req["width"];
        if(numStations<1 || numStations>8 || numJobs<1 || width<3 || width>21 || numJobs*width>400 || numJobs*6>400)
            err="invalid_job_shape";
        else{
            Object s=Object.create("Source");s.name="Source1";s.setLocation(-10,0,0);
            Object q=Object.create("Queue");q.name="Flow Control";q.setLocation(-5,0,0);
            Object d=Object.create("Sink");d.name="Sink1";d.setLocation(-5,-6,0);
            contextdragconnection(s,q,"A");
            for(int i=1;i<=numStations;i++){
                Object b=Object.create("Queue");b.name="Buffer"+string.fromNum(i);b.setLocation(0,2*(numStations+1)-4*i,0);
                Object w=Object.create("Processor");w.name="Workstation"+string.fromNum(i);w.setLocation(5,2*(numStations+1)-4*i,0);
                contextdragconnection(q,b,"A");contextdragconnection(b,w,"A");contextdragconnection(w,q,"A");
            }
            contextdragconnection(q,d,"A");
            s.setProperty("ArrivalStyle",2);s.setProperty("RepeatTable",0);s.setProperty("ArrivalSchedule",req["schedule"]);
            treenode tr=Tools.create("GlobalTable");tr.name="MCP_Route";
            treenode tl=Tools.create("GlobalTable");tl.name="CycleStats";
            Table rt=Table("MCP_Route");
            rt.setSize(numJobs,width);
            Table ct=Table("CycleStats");
            ct.setSize(numJobs,6);
            rt.setColHeader(1,"Product");
            for(int col=2;col<=width;col+=2){
                rt.setColHeader(col,"Station"+string.fromNum(col/2));
                rt.setColHeader(col+1,"Seconds"+string.fromNum(col/2));
            }
            Array fields=["JobID","Product","SourceExit","SinkEntry","CycleTime","Operations"];
            for(int col=1;col<=6;col++)ct.setColHeader(col,fields[col]);
            for(int j=1;j<=numJobs;j++){
                Array row=routes[j];
                for(int col=1;col<=width;col++)rt[j][col]=row[col];
            }
            Object src=Model.find("Source1");
            Object ctrl=Model.find("Flow Control");
            Object sink=Model.find("Sink1");
            src.setProperty("SendToPort","Object item=param(1);\nObject src=ownerobject(c);\nint id=src.stats.output.value+1;\nTable route=Table(\"MCP_Route\");\nTable logTable=Table(\"CycleStats\");\nif(id>route.numRows)return -1;\nitem.labels.assert(\"JobID\").value=id;\nitem.labels.assert(\"Product\").value=item.name;\nitem.labels.assert(\"Operation\").value=0;\nlogTable[id][1]=id;\nlogTable[id][2]=item.name;\nfor(int cc=3;cc<=logTable.numCols;cc++)logTable[id][cc]=-1;\nreturn 1;");
            ctrl.setProperty("SendToPort","Object item=param(1);\nObject ctrl=ownerobject(c);\nTable route=Table(\"MCP_Route\");\nint id=item.labels[\"JobID\"].value;\nint k=item.labels[\"Operation\"].value+1;\nif(2*k>route.numCols)return ctrl.outObjects.length;\nint station=route[id][2*k];\nif(station==0)return ctrl.outObjects.length;\nitem.labels[\"Operation\"].value=k;\nitem.labels.assert(\"ProcessTime\").value=route[id][2*k+1];\nreturn station;");
            for(int j=1;j<=numStations;j++){
                Object p=Model.find("Workstation"+string.fromNum(j));
                p.setProperty("ProcessTime","Object item=param(1);\nreturn item.labels[\"ProcessTime\"].value;");
            }
            treenode left=src.labels.assert("MCP_SourceExit");
            left.value="Object item=param(1);\nint id=item.labels[\"JobID\"].value;\nTable logTable=Table(\"CycleStats\");\nlogTable[id][3]=Model.time;";
            switch_flexscript(left,1);buildnodeflexscript(left);
            treenode e1=eventlisten(src,"OnExit",left,EVENT_PRE_LISTEN|EVENT_PERSIST|EVENT_PASS_THROUGH_PARAMS);
            treenode arrived=sink.labels.assert("MCP_SinkEntry");
            arrived.value="Object item=param(1);\nint id=item.labels[\"JobID\"].value;\nTable logTable=Table(\"CycleStats\");\nlogTable[id][4]=Model.time;\nlogTable[id][5]=Model.time-logTable[id][3];\nlogTable[id][6]=item.labels[\"Operation\"].value;";
            switch_flexscript(arrived,1);buildnodeflexscript(arrived);
            treenode e2=eventlisten(sink,"OnEntry",arrived,EVENT_PRE_LISTEN|EVENT_PERSIST|EVENT_PASS_THROUGH_PARAMS);
            result["listeners"]=[objectexists(e1),objectexists(e2)];
            result["schedule"]=src.getProperty("ArrivalSchedule");
            result["ports"]=[ctrl.inObjects.length,ctrl.outObjects.length];
        }
    }
    else
